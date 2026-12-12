"""Who is calling? Supabase login tokens (JWT), plus short-lived links for <video> and SSE.

Auth is switched on by setting SUPABASE_URL (modern signing keys, checked through the
project's public JWKS) and/or SUPABASE_JWT_SECRET (older shared-secret projects). With
neither set the app runs open as the single user "local": fine on your own machine."""

from __future__ import annotations

import os

import jwt
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

LOCAL_USER = "local"
LINK_TTL = 6 * 3600


class AuthError(Exception):
    pass


class Auth:
    def __init__(self, secret_key: str, supabase_url: str = "", jwt_secret: str = "") -> None:
        self.supabase_url = supabase_url.rstrip("/")
        self.jwt_secret = jwt_secret
        self.enabled = bool(self.supabase_url or self.jwt_secret)
        self._jwks = jwt.PyJWKClient(f"{self.supabase_url}/auth/v1/.well-known/jwks.json", cache_keys=True) if self.supabase_url else None
        self._links = URLSafeTimedSerializer(secret_key, salt="clip-link")

    @classmethod
    def from_env(cls) -> "Auth":
        return cls(os.environ.get("SECRET_KEY", "") or os.urandom(24).hex(),
                   os.environ.get("SUPABASE_URL", ""), os.environ.get("SUPABASE_JWT_SECRET", ""))

    def user_from_header(self, header: str | None) -> str:
        """The user id (Supabase `sub`) for an `Authorization: Bearer ...` header."""
        if not self.enabled:
            return LOCAL_USER
        if not header or not header.lower().startswith("bearer "):
            raise AuthError("Please sign in.")
        token = header[7:].strip()
        try:
            alg = jwt.get_unverified_header(token).get("alg", "")
            if alg.startswith("HS"):
                if not self.jwt_secret:
                    raise AuthError("Invalid token.")
                key = self.jwt_secret
            else:
                if not self._jwks:
                    raise AuthError("Invalid token.")
                key = self._jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=[alg], audience="authenticated", options={"require": ["exp", "sub"]})
        except AuthError:
            raise
        except jwt.PyJWTError as exc:
            raise AuthError("Your session expired. Please sign in again.") from exc
        return str(claims["sub"])

    # short-lived links for things a browser fetches without custom headers (<video>, EventSource)
    def make_link_token(self, user_id: str, job_id: str) -> str:
        return self._links.dumps([user_id, job_id])

    def check_link_token(self, token: str | None, job_id: str) -> str | None:
        """The user id the token was issued to, if it is valid for this job."""
        if not token:
            return None
        try:
            user_id, jid = self._links.loads(token, max_age=LINK_TTL)
        except (BadSignature, SignatureExpired, ValueError):
            return None
        return user_id if jid == job_id else None

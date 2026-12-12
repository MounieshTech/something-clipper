"""Optional Cloudflare R2 (S3 API) storage for finished clips.

Set R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET. Clips are uploaded
after rendering and served through short-lived presigned URLs, so video traffic bypasses
the backend. Without these variables clips are served from the local disk."""

from __future__ import annotations

import os
from pathlib import Path


class R2Storage:
    def __init__(self, account_id: str, key_id: str, secret: str, bucket: str, client=None) -> None:
        self.bucket = bucket
        if client is None:
            import boto3
            client = boto3.client(
                "s3", endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
                aws_access_key_id=key_id, aws_secret_access_key=secret, region_name="auto")
        self.client = client

    @classmethod
    def from_env(cls) -> "R2Storage | None":
        keys = [os.environ.get(k, "") for k in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")]
        return cls(*keys) if all(keys) else None

    @staticmethod
    def key(job_id: str, filename: str) -> str:
        return f"clips/{job_id}/{filename}"

    def upload(self, path: Path, job_id: str) -> None:
        self.client.upload_file(str(path), self.bucket, self.key(job_id, path.name), ExtraArgs={"ContentType": "video/mp4"})

    def url(self, job_id: str, filename: str, download: bool = False, expires: int = 3600) -> str:
        params = {"Bucket": self.bucket, "Key": self.key(job_id, filename)}
        if download:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=expires)

    def delete_job(self, job_id: str) -> None:
        prefix = f"clips/{job_id}/"
        resp = self.client.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        objs = [{"Key": o["Key"]} for o in resp.get("Contents", [])]
        if objs:
            self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objs})

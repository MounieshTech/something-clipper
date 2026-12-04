# Product Requirements Document — `something-clipper`

## 1. Goal
Build a clean, deployable AI Video Clipper with a **React + Vite (`shadcn/ui`, TanStack Router, TanStack Query)** frontend (`client/`) and a **Python FastAPI (`fastapi-users`, SQLAlchemy async, FFmpeg)** backend (`server/`).

## 2. Authentication & Access Control
- **Production Auth:** **Google OAuth only** via `fastapi-users` (`GoogleOAuth2` + JWT `BearerTransport`).
- **Development / Testing Auth:** Gated strictly behind `ENABLE_DEV_AUTH=true` in environment config (`POST /api/auth/dev-login`).
  - When `ENABLE_DEV_AUTH=true`, a "Dev Test Login" option issues a valid JWT for a dummy test user (`demo@something-clipper.local`) so all flows can be tested without Google OAuth credentials.
  - When `ENABLE_DEV_AUTH=false` (production), `/api/auth/dev-login` returns `404`/`403` and `/api/auth/providers` advertises Google OAuth only.

## 3. Core Capabilities & API Endpoints
1. **Health & Capabilities:** `GET /api/health`, `GET /api/config`
2. **Auth & Users (`fastapi-users`):**
   - `GET /api/auth/providers`
   - `GET /api/auth/google/authorize`, `GET /api/auth/google/callback`
   - `POST /api/auth/dev-login` (dev only)
   - `POST /api/auth/jwt/logout`
   - `GET /api/users/me`, `PATCH /api/users/me`
3. **Clipping Pipeline & Projects:**
   - `POST /api/process/estimate` — probe duration/URL metadata
   - `POST /api/jobs/upload` — upload MP4/MOV, probe, segment, render clips via FFmpeg
   - `POST /api/jobs/url` — download via `yt-dlp`, segment, render clips
   - `GET /api/jobs`, `GET /api/jobs/{job_id}`, `DELETE /api/jobs/{job_id}`
   - `GET /api/jobs/{job_id}/download-all` — download all clips as `.zip`
   - `GET /api/media/{job_id}/{filename}` — range-friendly MP4 streaming
4. **Clip Inspector & Editor:**
   - `GET /api/clips/{job_id}/{clip_index}/transcript`
   - `GET /api/clips/{job_id}/{clip_index}/scenes`
   - `GET /api/clips/{job_id}/{clip_index}/edl`
   - `POST /api/clips/{job_id}/{clip_index}/rerender` — trim start/end timestamps
   - `POST /api/clips/{job_id}/{clip_index}/reframe` — aspect ratio & crop X/Y overrides (`9:16`, `1:1`, `16:9`, `blur-bg`)
   - `POST /api/clips/{job_id}/{clip_index}/subtitle` & `DELETE /api/clips/{job_id}/{clip_index}/subtitle` — burn/remove `.ass` captions
   - `POST /api/clips/{job_id}/{clip_index}/hook` — burn top hook banner overlay
5. **AI Studio & BYOK Settings:**
   - `GET /api/settings/keys`, `PUT /api/settings/keys` — per-user masked API keys (`gemini_api_key`, `elevenlabs_api_key`, `fal_api_key`)
   - `POST /api/studio/titles` — generate viral titles, descriptions & tags (Gemini when configured, deterministic fallback otherwise)

## 4. Non-Goals (Out of Scope for v1)
- Stripe billing/subscriptions
- Multi-tenant distributed GPU worker cluster (jobs run asynchronously in FastAPI background tasks with SQLite persistence for easy single-container deployment)

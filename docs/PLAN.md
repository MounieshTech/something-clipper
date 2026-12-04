# Vertical-Slice Implementation Plan

Each slice delivers an end-to-end working capability across DB, API, UI, and tests:

## Slice 1 — Auth & App Shell
- **Backend:** Async SQLAlchemy (`aiosqlite`), `User` + `OAuthAccount` models, `fastapi-users` JWT + `GoogleOAuth2` router, gated `POST /api/auth/dev-login` (`ENABLE_DEV_AUTH`), `GET /api/auth/providers`.
- **Frontend:** `shadcn/ui` setup, TanStack Router (`/` Generator, `/projects`, `/studio`, `/settings`, `/login`), TanStack Query `QueryClientProvider`, sidebar layout with live auth state.
- **Test:** Auth provider flag tests, dev-login disabled when `ENABLE_DEV_AUTH=false`, authenticated `/api/users/me`.

## Slice 2 — Clip Generator & Project History
- **Backend:** SQLite `ClipJob` & `ClipRecord` persistence, `/api/process/estimate`, `/api/jobs/upload`, `/api/jobs/url`, `/api/jobs`, `/api/jobs/{id}`, `/api/jobs/{id}/download-all`, `/api/media/{id}/{file}`.
- **Frontend:** Generator form (Upload/URL, aspect ratio, duration, count), live TanStack Query polling (`refetchInterval`), Projects history route, ZIP download.
- **Test:** Upload synthetic MP4 → FFmpeg produces clips → `GET /api/jobs/{id}` completed → media & ZIP download HTTP 200.

## Slice 3 — Per-Clip Editor (Transcript, Scenes, Trim, Reframe, Subtitles, Hook)
- **Backend:** Transcript/scenes/EDL artifact storage + `/rerender`, `/reframe`, `/subtitle` (`.ass` burn-in), `/hook` (`drawtext`/banner).
- **Frontend:** `/jobs/$jobId` detail & interactive clip editor drawer/panel using TanStack Query mutations + optimistic cache invalidation.
- **Test:** Rerender, reframe, subtitle burn/remove, and hook endpoints verified via pytest + FFprobe output checks.

## Slice 4 — BYOK Settings & YouTube Studio Helper
- **Backend:** `UserApiKeys` table, masked key read/write (`/api/settings/keys`), `/api/studio/titles` (Gemini REST call if key present, structured fallback otherwise).
- **Frontend:** `/settings` BYOK form + `/studio` title/description/tags generator.
- **Test:** Key masking & persistence + studio title generation test.

# something-clipper Engineering Guide

This repository follows Matt Pocock's AI SDLC workflow: **PRD → Tracer-Bullet Vertical Slices → Tight Automated Feedback Loops**.

## Repository Structure

```text
something-clipper/
├── AGENTS.md                 # Repo conventions & verification commands
├── docs/
│   ├── PRD.md                # Product requirements, auth rules, API contract
│   └── PLAN.md               # Vertical slice implementation plan
├── client/                   # React + Vite + TypeScript + shadcn/ui + TanStack
│   ├── src/
│   │   ├── components/       # UI primitives (ui/) and domain feature panels
│   │   ├── lib/              # API client, auth token helpers, formatters
│   │   ├── routes/           # TanStack Router code-based route tree & pages
│   │   └── main.tsx          # QueryClientProvider + RouterProvider
└── server/                   # Python + FastAPI + FastAPI Users + SQLAlchemy + FFmpeg
    ├── app/
    │   ├── core/             # Config, async SQLAlchemy DB, security
    │   ├── auth/             # FastAPI Users (Google OAuth + gated dev login)
    │   ├── routers/          # Modular FastAPI routers (jobs, clips, studio, settings)
    │   ├── services/         # FFmpeg, probing, subtitles, reframing, AI/fallback helpers
    │   ├── models/           # SQLAlchemy ORM models
    │   └── schemas/          # Pydantic request/response schemas
    └── tests/                # Pytest integration tests using FastAPI TestClient/httpx
```

## Verification Loops

Run both checks after any slice change:

- **Backend tests:** `cd server && .\.venv\Scripts\python.exe -m pytest`
- **Frontend lint & build:** `cd client && npm run lint && npm run build`

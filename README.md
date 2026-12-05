# something-clipper (ClipSome)

AI Video Clipper built with **Matt Pocock's AI SDLC** (PRD + tracer-bullet vertical slices + tight verification loops):

- **`client/`**: React + Vite + TypeScript + `shadcn/ui` + **TanStack Router** + **TanStack Query**
- **`server/`**: Python + FastAPI + **FastAPI Users** (Google OAuth2 + gated dev test login) + SQLAlchemy async (SQLite) + **FFmpeg**

## Repository Layout

```text
something-clipper/
├── AGENTS.md                 # Engineering conventions & test commands
├── docs/
│   ├── PRD.md                # Product requirements & API contract
│   └── PLAN.md               # Vertical-slice plan
├── client/                   # Vite + React + shadcn/ui + TanStack frontend
├── server/                   # FastAPI + FastAPI Users + FFmpeg backend
└── docker-compose.yml        # Containerized deployment
```

## Authentication Setup

- **Development / Testing:** `ENABLE_DEV_AUTH=true` (default in `server/.env.example`) enables the **Test Account Login** button (`POST /api/auth/dev-login`) so you can sign in and test all flows immediately without OAuth credentials.
- **Production (Google OAuth Only):** Set `ENABLE_DEV_AUTH=false` and configure `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URL`, and `JWT_SECRET` in `server/.env`.

## Run Locally

### 1. Python Server (`server/`)

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Vite Client (`client/`)

```powershell
cd client
npm install
npm run dev
```

Open `http://localhost:5173`.

## Verification

```powershell
# Backend integration tests
cd server
.\.venv\Scripts\python.exe -m pytest -v

# Frontend lint & production build
cd client
npm run lint
npm run build
```

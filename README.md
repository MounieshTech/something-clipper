# something-clipper

AI video clipper structured with **separate `client/` (React + Vite + TypeScript + Tailwind)** and **`server/` (Python + FastAPI + FFmpeg)** workspaces for clean development and deployment.

## Repository Layout

```text
something-clipper/
├── client/               # React + Vite + TypeScript frontend
├── server/               # Python FastAPI backend + FFmpeg job pipeline
└── docker-compose.yml    # Containerized client (Nginx) + server deployment
```

## Prerequisites

- **Node.js 20+** and `npm`
- **Python 3.11+**
- **`ffmpeg` & `ffprobe`** on `PATH` (required for probing & rendering clips)
- Optional: **`yt-dlp`** on `PATH` (required for remote URL downloads)

## Local Development

### 1. Start the Python server (`server/`)

```bash
cd server
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs will be available at `http://localhost:8000/docs`.

### 2. Start the Vite client (`client/`)

```bash
cd client
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests directly to `http://localhost:8000` in development.

## Production / Docker Deployment

```bash
docker compose up --build
```

- **Frontend (Nginx):** `http://localhost:3000` (proxies `/api/*` to `server:8000`)
- **Backend (FastAPI):** `http://localhost:8000`

You can also deploy `client/` (static `npm run build` output in `client/dist/`) to Vercel or Cloudflare Pages and set `VITE_API_BASE_URL` to your hosted Python server URL.

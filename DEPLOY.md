# Deploying clipsome (free)

```
Browser ──▶ Cloudflare Pages (React frontend)
   │             │ login
   │             ▼
   │         Supabase (login + Postgres)
   ▼
Cloudflare Tunnel ──▶ Oracle Cloud free VM ──▶ Docker: Flask + ffmpeg + Whisper
                                                    │
                                                    ▼
                                          Cloudflare R2 (finished clips)
```

Everything is optional except the VM and the frontend: with no Supabase variables the app runs open for one user; with no `DATABASE_URL` it uses SQLite on the VM's disk; with no R2 variables clips stay on the disk.

## 1. Accounts (all have free tiers)
- Oracle Cloud (always-free ARM VM; needs a card for verification, not charged)
- Cloudflare (Pages, Tunnel, R2). R2 asks for a card but stays free under 10 GB.
- Supabase (login + Postgres)
- OpenRouter (the API key you already use)
- A domain on Cloudflare is optional. Without one you get `https://<name>.pages.dev` for the app and a `trycloudflare`-style URL only for quick tunnels; for a stable API address add a domain (about $10/year) or use a Cloudflare-managed free subdomain if you have one.

## 2. Supabase
1. New project. Note the project URL, the `anon` public key (Settings → API).
2. Authentication → Providers: email is on by default; add Google if you want it.
3. Authentication → URL Configuration: set *Site URL* to your Pages URL (and `http://localhost:5173` as an extra redirect for testing).
4. Optional Postgres for job records instead of SQLite: Settings → Database → *Connection pooling* → copy the URI (port 6543) into `DATABASE_URL`. The `jobs` table is created automatically.

## 3. Cloudflare R2 (optional but recommended)
1. R2 → create bucket `clipsome-clips`.
2. R2 → Manage API tokens → create a token with *Object Read & Write* on that bucket. Note the account id, access key id and secret.

## 4. The VM (Oracle)
1. Create an *Ampere A1* instance (Ubuntu 22.04/24.04, 4 OCPU, 24 GB). In the VCN's security list you do **not** need to open any port: the tunnel connects outward.
2. SSH in and install Docker: `curl -fsSL https://get.docker.com | sh && sudo usermod -aG docker $USER` (log out and in).
3. `git clone https://github.com/MounieshTech/something-clipper && cd something-clipper && git checkout feature/deploy-auth-db`
4. `cp .env.example .env` and fill in (uncomment what you use):
   `OPENROUTER_API_KEY`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SECRET_KEY` (any long random string), `CORS_ORIGINS` (your Pages URL), optionally `DATABASE_URL` and the four `R2_*` values.

## 5. Cloudflare Tunnel (gives the VM a public HTTPS address)
1. Cloudflare dashboard → Zero Trust → Networks → Tunnels → *Create a tunnel* (Cloudflared). Copy the **token** into `.env` as `TUNNEL_TOKEN`.
2. Add a *public hostname*, e.g. `api.yourdomain.com` → service `http://backend:5000`.
3. On the VM: `docker compose up -d --build` (the first build takes several minutes). Check: `curl https://api.yourdomain.com/api/config`.

## 6. Frontend on Cloudflare Pages
1. Workers & Pages → Create → Pages → connect the GitHub repo, branch `feature/deploy-auth-db` (or `main` after merging).
2. Build settings: *Root directory* `frontend`, *Build command* `npm run build`, *Output directory* `dist`.
3. Environment variable: `VITE_API_URL=https://api.yourdomain.com`.
4. Deploy. Put the resulting `https://….pages.dev` URL in the VM's `CORS_ORIGINS` and in Supabase's Site URL, then `docker compose up -d` again.

## 7. Day to day
- Update: `git pull && docker compose up -d --build`
- Logs: `docker compose logs -f backend`
- Back up: the `clipper-data` volume (SQLite file and any local clips).

## Limits to know
- **One worker process** runs jobs one at a time (CPU-bound). Each user may have 2 active jobs (`MAX_ACTIVE_PER_USER`); expect a queue with more than a few simultaneous users. To scale, move the queue to Redis and run workers on more machines.
- **After a restart** finished jobs stay visible but "Create more" is unavailable for them.
- **YouTube links** can be blocked from datacenter addresses; uploads always work.
- Free OpenRouter models are rate limited and shared by all your users.
- No payments, quotas per plan or admin panel yet.
- The Docker image and the Oracle/Cloudflare/Supabase steps could not be run from the build environment: follow them once and report any step that fails.

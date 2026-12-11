# Face Gallery — AI-Powered Photo Organizer

Self-hostable web application that converts a public Google Drive folder link into an AI-organized, face-grouped, shareable photo gallery powered by **Immich**.

---

## Architecture Overview

```text
Next.js Frontend (frontend/)
  ├── Creator UI (/login, /, /my-galleries)       ──[JWT Bearer]──▶ FastAPI API (backend/)
  └── Public Gallery (/g/[token], people, photos) ──[Unauthenticated]──▶ FastAPI API
                                                                            │
                  ┌─────────────────────────────────────────────────────────┤
                  ▼                                                         ▼
       PostgreSQL + StorageBackend (Local FS / S3 interface)     Redis + Celery Worker
                                                                            │
                                                       ┌────────────────────┴────────────────────┐
                                                       ▼                                         ▼
                                             Google Drive API v3                        Immich Server + ML
                                           (Public Traversal + DL)               (Upload, Face Detect, Faces)
```

### Key Architectural Decisions
- **Immich as the Face Engine:** Immich handles face detection, embedding generation, and clustering. We never implement face ML from scratch.
- **Strict Per-Gallery Isolation (Option B):** A single Immich service account + per-gallery Immich Album is used for simplicity, while our `Person` and `PersonPhoto` tables are strictly scoped to `gallery_id`. People are synced exclusively from `GET /api/faces?id={assetId}` for assets belonging to that gallery, and representative face thumbnails are cropped directly from that gallery's own photos—preventing cross-gallery photo or thumbnail leakage.
- **Authentication Split:** Gallery creators authenticate via HS256 JWT (`POST /api/auth/register`, `POST /api/auth/login`) to create, retry, and delete galleries. Anyone with a high-entropy `/g/{public_token}` link can browse and download originals with **no login required**.
- **Storage Abstraction:** `StorageBackend` (`app/services/storage/base.py`) isolates storage reads, streams, and deletes so S3-compatible object storage can replace `LocalStorageBackend` without changing callers.

---

## Quick Start (Docker Compose)

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
Edit `.env` and set:
- `JWT_SECRET_KEY`: strong random secret (32+ characters)
- **Google Drive credentials (pick one):**
  - **Recommended — Service Account JSON:** Place your Google Service Account key at `./secrets/google-service-account.json` and set `GOOGLE_SERVICE_ACCOUNT_FILE=/app/secrets/google-service-account.json` (avoids anonymous API-key `alt=media` blocks).
  - **Fallback — API Key:** `GOOGLE_DRIVE_API_KEY` with **Google Drive API** enabled.
- `IMMICH_API_KEY`: Immich API key (created inside Immich at `http://localhost:2283` → Account Settings → API Keys after first startup)

### 2. Start the Stack
```powershell
docker compose up -d
```

| Service | Port | Purpose |
|---|---|---|
| `frontend` | `3000` | Next.js web application |
| `backend` | `8000` | FastAPI REST & streaming API (`/api/docs`) |
| `worker` | — | Celery worker (Drive scan, download, Immich sync) |
| `app-postgres` | `5433` | Application PostgreSQL database |
| `app-redis` | `6379` | Celery broker & result backend |
| `immich-server` | `2283` | Immich API & web UI |
| `immich-machine-learning` | — | Immich face detection & recognition models |

### 3. Verify Health
- `GET http://localhost:8000/health` (liveness)
- `GET http://localhost:8000/health/ready` (verifies PostgreSQL, Redis, and Immich connectivity)

---

## Local Development & Testing

### Backend Unit & Integration Tests (Mocked Drive & Immich)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
```

### Live Immich End-to-End Test
With Immich running and an API key generated:
```powershell
$env:RUN_IMMICH_E2E="1"
$env:IMMICH_BASE_URL="http://localhost:2283/api"
$env:IMMICH_API_KEY="your-immich-api-key"
pytest tests/test_immich_e2e.py -v
```

### Frontend Typecheck & Build
```powershell
cd frontend
npm install
npm run typecheck
npm run build
```

---

## Deploying to Production (Vercel Frontend + Docker Backend)

Because the backend relies on **Celery workers**, **Redis**, **persistent photo storage**, and **Immich** (Docker containers), deploy the frontend and backend separately:

1. **Frontend on Vercel (`vercel.json`):**
   - [vercel.json](vercel.json) is configured to build and deploy `frontend/` (or set **Root Directory** to `frontend` in Vercel Project Settings).
   - Set Vercel environment variable:
     - `NEXT_PUBLIC_API_URL=https://api.yourdomain.com`
2. **Backend + Worker + Immich on a Docker/VPS host (Railway, Render, Fly.io, DigitalOcean, etc.):**
   - Run the Docker Compose stack (excluding `frontend` if hosted on Vercel):
     ```bash
     docker compose up -d app-postgres app-redis immich-postgres immich-redis immich-machine-learning immich-server backend worker
     ```
   - Set environment variables on your backend/worker host:
     - `CORS_ORIGINS=https://your-vercel-app.vercel.app`
     - `JWT_SECRET_KEY=<long-random-secret>`
     - `IMMICH_API_KEY=<immich-api-key>`
     - `GOOGLE_SERVICE_ACCOUNT_JSON=<single-line-json>` *(generate from your downloaded key without committing it to Git)*:
       ```powershell
       (Get-Content .\backend\face-517314-907ed40ffb51.json -Raw | ConvertFrom-Json | ConvertTo-Json -Compress)
       ```

---

## API Endpoints Summary

### Creator Auth & Gallery Management (JWT Bearer Required)
- `POST /api/auth/register` — Register creator account & return JWT
- `POST /api/auth/login` — Sign in & return JWT
- `GET /api/auth/me` — Current creator profile
- `POST /api/galleries` — Validate public Google Drive URL & start ingestion pipeline
- `GET /api/my/galleries` — List creator's galleries
- `POST /api/galleries/{gallery_id}/retry` — Retry failed photos / pipeline
- `DELETE /api/galleries/{gallery_id}` — Delete gallery & schedule storage/Immich cleanup

### Public Visitor Endpoints (No Auth Required)
- `GET /api/galleries/{public_token}` — Gallery status & summary
- `GET /api/galleries/{public_token}/progress` — Live counts & recent errors
- `GET /api/galleries/{public_token}/people` — Detected people sorted by photo count
- `GET /api/galleries/{public_token}/people/{person_id}` — Person details
- `GET /api/galleries/{public_token}/people/{person_id}/thumbnail` — Face avatar stream
- `GET /api/galleries/{public_token}/people/{person_id}/photos` — Paginated person photos
- `GET /api/galleries/{public_token}/photos` — Chronological All Photos (includes photos without faces)
- `GET /api/galleries/{public_token}/photos/{photo_id}/thumbnail` — JPEG grid thumbnail
- `GET /api/galleries/{public_token}/photos/{photo_id}/original?download=1` — Streaming original download with original filename

---

## Troubleshooting

- **Google Drive folder returns 403:** Ensure the folder is shared as *"Anyone with the link can view"* and `GOOGLE_DRIVE_API_KEY` has Google Drive API enabled in Google Cloud Console without incompatible HTTP referrer restrictions (requests come from the backend server).
- **Immich unhealthy on first boot:** `immich-machine-learning` downloads ML weights on first run; wait 30–90 seconds and inspect `docker compose logs immich-machine-learning`.
- **HEIC images in browser:** Browsers other than Safari cannot render raw HEIC in `<img>`. The backend automatically generates JPEG thumbnails for grid/lightbox viewing while preserving the original `.heic` file for downloads.

---

## Requirements Status Checklist

- [x] Phase 1: Foundation, Docker Compose stack, PostgreSQL + Alembic, Redis/Celery, JWT auth, Health probes
- [x] Phase 2: Public Google Drive URL validation (SSRF-safe), recursive traversal, streaming downloads, storage abstraction, thumbnails, deduplication
- [x] Phase 3: Immich service layer, asset upload, album association, job queue polling, gallery-isolated people sync & face crops
- [x] Phase 4: Authenticated creator gallery APIs, unauthenticated public gallery/people/photo APIs, chunked original streaming downloads, cleanup
- [x] Phase 5: Next.js + TypeScript + Tailwind frontend (landing, JWT login/register, my galleries, live progress, people dashboard, person gallery, all photos, full-screen viewer)
- [x] Phase 6: Unit/integration tests, restart recovery tests, live Immich E2E test harness, documentation

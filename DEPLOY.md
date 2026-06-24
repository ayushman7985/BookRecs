# Deploy BookRecs — Render (API + DB) + Vercel (frontend)

This project splits across two hosts:

| Part | Host | What runs |
|------|------|-----------|
| **Backend + PostgreSQL** | [Render](https://render.com) | FastAPI API, user auth, recommendations |
| **Frontend** | [Vercel](https://vercel.com) | Static `index.html` UI |

```
Browser  →  Vercel (your-app.vercel.app)
                ↓ API calls
            Render  (bookrecs-api.onrender.com)
                ↓
            Render PostgreSQL
```

---

## Before you start

1. **Push the repo to GitHub** (required by both Render and Vercel).
2. Confirm `data/books.csv` and `data/ratings.csv` are in the repo (~70 MB total).
3. Have accounts on [render.com](https://render.com) and [vercel.com](https://vercel.com).

---

## Part 1 — Deploy backend + database on Render

### Option A: Blueprint (recommended)

1. Open [Render Dashboard](https://dashboard.render.com) → **New** → **Blueprint**.
2. Connect your GitHub repo (`BookRecs` or your fork).
3. Render reads `render.yaml` and creates:
   - **bookrecs-db** — PostgreSQL (free tier)
   - **bookrecs-api** — Python web service
4. Click **Apply**.
5. Wait for the deploy to finish (first deploy may take **3–5 minutes** while ML caches load).
6. Copy your API URL, e.g. `https://bookrecs-api.onrender.com`.

### Option B: Manual setup

**PostgreSQL**

1. **New** → **PostgreSQL** → name `bookrecs-db`, database `bookrecs`, user `bookrecs`.
2. Choose **Free** plan → **Create**.
3. On the database page, copy the **Internal Database URL** (for the API service).

**Web service**

1. **New** → **Web Service** → connect the same repo.
2. Settings:

| Setting | Value |
|---------|-------|
| Name | `bookrecs-api` |
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `cd backend && uvicorn app:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |

3. **Environment variables:**

| Key | Value |
|-----|-------|
| `DATABASE_URL` | Paste Internal Database URL from Postgres |
| `JWT_SECRET` | Long random string (Render can generate one) |
| `CORS_ORIGINS` | `https://your-app.vercel.app` (set after Vercel deploy) |

4. **Create Web Service** and wait for deploy.

### Verify Render

```powershell
Invoke-RestMethod https://bookrecs-api.onrender.com/health
```

Expected:

```json
{
  "status": "ok",
  "books_loaded": 10000,
  "collaborative_filtering": true,
  "ratings_available": true,
  "auth_enabled": true
}
```

> **Free tier note:** Render spins down after ~15 minutes of inactivity. The first request after sleep can take **30–60 seconds**.

---

## Part 2 — Deploy frontend on Vercel

1. Open [Vercel Dashboard](https://vercel.com/dashboard) → **Add New** → **Project**.
2. Import the same GitHub repo.
3. **Important settings:**

| Setting | Value |
|---------|-------|
| **Root Directory** | `frontend` |
| Framework Preset | Other |
| Build Command | `npm run vercel-build` (auto-detected from `package.json`) |
| Output Directory | `.` |

4. **Environment variables** (Production):

| Key | Value |
|-----|-------|
| `BOOKRECS_API_URL` | `https://bookrecs-api.onrender.com` (your Render URL, **no trailing slash**) |

5. Click **Deploy**.
6. Copy your Vercel URL, e.g. `https://bookrecs.vercel.app`.

---

## Part 3 — Connect frontend and backend

### 1. Update Render CORS

In Render → **bookrecs-api** → **Environment**:

```
CORS_ORIGINS=https://bookrecs.vercel.app
```

Use your real Vercel URL. Multiple origins: comma-separated, no spaces.

Save → Render redeploys automatically.

### 2. Confirm Vercel API URL

In Vercel → Project → **Settings** → **Environment Variables**:

```
BOOKRECS_API_URL=https://bookrecs-api.onrender.com
```

Redeploy if you changed it after the first deploy.

---

## Part 4 — End-to-end test

1. Open your **Vercel URL** in the browser.
2. Home page should load book rails (not empty).
3. **Account** → Sign up with email + password.
4. Rate a book, add to **My Books** / **Wishlist**.
5. Refresh — data should persist (PostgreSQL on Render).

### Quick API test from browser console (on Vercel site)

```javascript
fetch("https://bookrecs-api.onrender.com/health").then(r => r.json()).then(console.log)
```

---

## Architecture reference

| File | Purpose |
|------|---------|
| `render.yaml` | Render Blueprint (Postgres + API) |
| `runtime.txt` | Python version for Render |
| `frontend/vercel.json` | Vercel routing + build |
| `frontend/scripts/generate-config.mjs` | Writes `config.js` with API URL at build time |
| `backend/config.py` | `DATABASE_URL` normalization (`postgres://` → `postgresql://`) |

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `connection refused` to `localhost:5433` | **`DATABASE_URL` is not linked.** Render → `bookrecs-api` → **Environment** → **Add** → **Add from database** → pick `bookrecs-db` → key `DATABASE_URL` → Save → **Manual Deploy** |
| Empty home / "Could not load books" | Check `BOOKRECS_API_URL` on Vercel; open `/health` on Render |
| CORS error in browser console | Set `CORS_ORIGINS` on Render to your exact Vercel URL (`https://…`) |
| Render deploy fails on health check | First boot is slow; check **Logs** for errors; retry deploy |
| `connection refused` to database | Ensure `DATABASE_URL` uses Render **Internal** URL on the API service |
| Auth works locally but not production | Confirm `JWT_SECRET` is set on Render (Blueprint generates it) |
| Vercel shows old API URL | Redeploy after changing `BOOKRECS_API_URL` |
| 502 / timeout on Render | Free tier cold start — wait 60s and retry |

---

## Optional: deploy API with Docker on Render

Instead of Python runtime, you can use **Docker** on Render:

- Dockerfile already copies `backend/`, `frontend/`, and `data/`.
- Set **Docker** as runtime and point to the root `Dockerfile`.
- Same env vars: `DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS`.

---

## Costs (as of 2026)

| Service | Free tier |
|---------|-----------|
| Render Web Service | 750 hrs/month, sleeps when idle |
| Render PostgreSQL | Free for 90 days, then paid |
| Vercel | Hobby free for personal projects |

For a always-on demo, consider Render paid web + database plans.

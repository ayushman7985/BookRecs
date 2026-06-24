# BookRecs — Book Recommendation System

A full-stack book recommendation app with **content-based** search (TF-IDF), **collaborative filtering** (goodbooks-10k ratings), personalized home rails, star ratings, and a simple web UI.

## Features

- **Browse & search** books by title, author, genre, or mood
- **Similar books** via content similarity
- **Star ratings** (saved in your browser) with **recommend from my taste**
- **Personalized home** based on viewing history and your ratings
- **Collaborative filtering** using `ratings.csv` (6M+ ratings from goodbooks-10k)
- **My Books**, **Wishlist**, and **History** (synced to your account when logged in)
- **JWT authentication** with sign up, log in, and saved user state

## Project structure

```
book rec/
├── backend/
│   ├── app.py                    # FastAPI server + auth routes
│   ├── auth_utils.py             # JWT + password hashing
│   ├── database.py               # PostgreSQL users + saved state
│   ├── deps.py                   # Auth dependencies
│   ├── recommender.py            # Content-based + hybrid logic
│   ├── collaborative.py          # Item-based CF from ratings.csv
│   ├── data.py                   # Dataset loading
│   ├── download_kaggle_dataset.py
│   └── config.py
├── frontend/
│   └── index.html                # Web UI
├── data/
│   ├── books.csv                 # Book catalog
│   ├── ratings.csv               # User ratings (goodbooks-10k)
├── docker/
│   └── postgres/init.sql         # DB tables created on first run
├── Dockerfile
├── docker-compose.yml            # API + Postgres + pgAdmin
├── data/
│   ├── books.csv                 # Book catalog
│   ├── ratings.csv               # User ratings (goodbooks-10k)
│   └── recommender_cache.pkl     # Auto-generated TF-IDF cache
└── requirements.txt
```

## Requirements

- **Docker Desktop** (recommended), or Python 3.10+ for local dev
- ~500 MB disk space (dataset + caches)

---

## Run with Docker (PostgreSQL + pgAdmin)

### 1. Make sure dataset exists

`data/books.csv` must be present. If not:

```powershell
pip install -r requirements.txt
python backend/download_kaggle_dataset.py --dataset goodbooks-10k --source github --force
```

### 2. Start all containers

```powershell
cd "D:\book rec"
docker compose up --build
```

This starts three services:

| Service | URL | Purpose |
|---------|-----|---------|
| **api** | [http://localhost:8080](http://localhost:8080) | BookRecs web app |
| **pgAdmin** | [http://localhost:5050](http://localhost:5050) | Database GUI |
| **PostgreSQL** | `localhost:5433` | Database server (5433 avoids conflict with local Postgres) |

### 3. Open pgAdmin and view tables

1. Go to [http://localhost:5050](http://localhost:5050)
2. Log in:
   - **Email:** `admin@bookrecs.com`
   - **Password:** `admin`
3. **Register server** (first time only):
   - **Name:** `BookRecs`
   - **Host:** `db` (important — Docker service name, not `localhost`)
   - **Port:** `5432` (Docker pgAdmin) or `5433` (Windows pgAdmin app)
   - **Username:** `bookrecs`
   - **Password:** `bookrecs`
   - **Database:** `bookrecs`
4. Expand: **BookRecs → Databases → bookrecs → Schemas → public → Tables**

You should see:

| Table | Contents |
|-------|----------|
| `users` | Sign-up accounts (email, username, password hash) |
| `user_state` | My Books, Wishlist, History, ratings (JSONB) |

### 4. Stop containers

```powershell
docker compose down
```

To remove database data too: `docker compose down -v`

---

## Local setup (without Docker)

### 1. Clone or open the project

```powershell
cd "D:\book rec"
```

### 2. Create a virtual environment (recommended)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Download the dataset

**Recommended (full features including collaborative filtering):**

```powershell
python backend/download_kaggle_dataset.py --dataset goodbooks-10k --source github --force
```

This downloads 10,000 books and ~6 million ratings. No Kaggle account needed when using `--source github`.

**Alternative — richer book metadata (content-based only):**

```powershell
kaggle auth login
python backend/download_kaggle_dataset.py --dataset goodreads-best --force
```

> Collaborative filtering needs matching book IDs in `books.csv` and `ratings.csv`. Use **goodbooks-10k** for full CF support. With the Goodreads dataset, taste recommendations still work via content similarity.

### 5. Start PostgreSQL locally (or use Docker `db` service only)

If not using full Docker compose, run Postgres and set:

```env
DATABASE_URL=postgresql://bookrecs:bookrecs@localhost:5433/bookrecs
```

Copy `.env.example` to `.env` and adjust if needed.

### 6. Start the server

```powershell
cd backend
python -m uvicorn app:app --reload --host 127.0.0.1 --port 8080
```

If port 8080 is blocked on Windows, try `8000` or `8888`.

### 7. Open the app

Visit [http://127.0.0.1:8080](http://127.0.0.1:8080)

API docs: [http://127.0.0.1:8080/docs](http://127.0.0.1:8080/docs)

## How to use

1. **Browse** books on the home page or use **Browse** / **Genres**.
2. **Open a book** to see details, similar titles, and **rate it 1–5 stars**.
3. Go to **Recommendations → Based on my taste** and click **Recommend from my ratings**.
4. Your **History** and **ratings** personalize the home page automatically.

## Authentication

The app uses **JWT bearer tokens** (7-day expiry). Users can sign up and log in from the **Account** menu in the top-right.

When logged in, your **ratings**, **history**, **My Books**, and **Wishlist** are saved to **PostgreSQL** and restored on your next visit.

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/signup` | Create account `{email, username, password, display_name?}` |
| POST | `/auth/login` | Log in `{email, password}` → returns `access_token` |
| GET | `/auth/me` | Current user profile (requires `Authorization: Bearer <token>`) |
| GET | `/user/state` | Load saved library state |
| PUT | `/user/state` | Save library state |

Guests can still browse and use local storage without an account.

## API endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Server status, book count, CF enabled |
| GET | `/books` | List books (paginated) |
| GET | `/books/search?q=` | Content-based search |
| GET | `/books/{id}` | Book details |
| GET | `/books/{id}/similar` | Similar books (content) |
| GET | `/recommend?q=` | Mood / text recommendations |
| POST | `/recommend/taste` | Recommend from user star ratings |
| POST | `/recommend/personalized` | Personalized home sections |
| GET | `/genres` | Genre list with counts |

### Example: taste-based recommendations

```powershell
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8080/recommend/taste" `
  -ContentType "application/json" `
  -Body '{"ratings":[{"book_id":"258","rating":5},{"book_id":"260","rating":4}],"limit":10}'
```

## How recommendations work

| Method | Used when |
|--------|-----------|
| **Content-based (TF-IDF)** | Search, mood queries, similar books, fallback taste recs |
| **Collaborative filtering** | User has rated books whose IDs exist in `ratings.csv` |
| **Personalized home** | Blends your ratings, viewing history, and popular books |

On first startup with `ratings.csv`, the collaborative index is built once and cached to `data/cf_cache.pkl` (may take 1–2 minutes).

## Explore the dataset

```powershell
python backend/explore_data.py
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| "Could not load books" / empty home | Start the server and open `http://127.0.0.1:8080`, not the HTML file directly |
| Port already in use | Change `--port 8080` to another port |
| CF not enabled in `/health` | Re-import goodbooks-10k so `books.csv` IDs match `ratings.csv` |
| Slow first launch | Normal — TF-IDF and CF caches are being built |
| pgAdmin can't connect | Docker pgAdmin: host `db`, port `5432`. Windows pgAdmin: host `localhost`, port `5433` |
| API can't reach database | Wait for Postgres healthcheck; run `docker compose ps` |

## Deploy to production (Render + Vercel)

Full step-by-step guide: **[DEPLOY.md](DEPLOY.md)**

| Host | Runs |
|------|------|
| **Render** | FastAPI backend + PostgreSQL |
| **Vercel** | Frontend (`frontend/`) |

Quick summary:

1. Render: **New → Blueprint** → connect repo → uses `render.yaml`
2. Vercel: import repo, set **Root Directory** to `frontend`, add `BOOKRECS_API_URL=https://your-api.onrender.com`
3. Render: set `CORS_ORIGINS` to your Vercel URL

## Tech stack

- **Backend:** FastAPI, pandas, scikit-learn, PostgreSQL
- **Frontend:** HTML, CSS, vanilla JavaScript
- **Infrastructure:** Docker, pgAdmin
- **Data:** [goodbooks-10k](https://github.com/zygmuntz/goodbooks-10k) (CC BY-SA 4.0)

## License

Book data is subject to the goodbooks-10k / Goodreads dataset licenses. Application code is for educational use.

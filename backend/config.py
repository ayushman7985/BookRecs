from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parent.parent

_env_file = PROJECT_ROOT / ".env"
if _env_file.exists():
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

DATA_PATH = PROJECT_ROOT / "data" / "books.csv"
RATINGS_PATH = PROJECT_ROOT / "data" / "ratings.csv"
CACHE_PATH = PROJECT_ROOT / "data" / "recommender_cache.pkl"
CF_CACHE_PATH = PROJECT_ROOT / "data" / "cf_cache.pkl"

def _normalize_database_url(url: str) -> str:
    # Render/Heroku provide postgres://; psycopg2 expects postgresql://
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://") :]
    return url


def _resolve_database_url() -> str:
    # Render may expose the linked DB as DATABASE_URL or DATABASE_INTERNAL_URL
    url = os.getenv("DATABASE_URL") or os.getenv("DATABASE_INTERNAL_URL")
    if url:
        return _normalize_database_url(url)

    if os.getenv("RENDER") == "true":
        raise RuntimeError(
            "DATABASE_URL is not set on Render. In the bookrecs-api service: "
            "Environment → Add variable → Link database bookrecs-db → DATABASE_URL, "
            "then redeploy."
        )

    return _normalize_database_url(
        "postgresql://bookrecs:bookrecs@localhost:5433/bookrecs"
    )


DATABASE_URL = _resolve_database_url()

JWT_SECRET = os.getenv("JWT_SECRET", "bookrecs-dev-secret-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60 * 24 * 7


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "*").strip()
    if not raw or raw == "*":
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


CORS_ORIGINS = _parse_cors_origins()

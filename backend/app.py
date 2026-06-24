from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from auth_utils import create_access_token, hash_password, verify_password
from config import CORS_ORIGINS, PROJECT_ROOT, RATINGS_PATH
from database import (
    create_user,
    get_user_by_email,
    get_user_by_username,
    get_user_state,
    init_db,
    save_user_state,
)
from deps import get_current_user, get_optional_user
from recommender import BookRecommender

recommender: BookRecommender | None = None


class UserRating(BaseModel):
    book_id: str
    rating: float = Field(ge=1, le=5)


class TasteRequest(BaseModel):
    ratings: list[UserRating]
    limit: int = Field(default=20, ge=1, le=50)


class PersonalizedRequest(BaseModel):
    history_ids: list[str] = Field(default_factory=list)
    ratings: list[UserRating] = Field(default_factory=list)
    limit: int = Field(default=12, ge=1, le=30)


class SignupRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(default="", max_length=80)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


class UserStateRequest(BaseModel):
    my_books: list[dict] = Field(default_factory=list)
    wishlist: list[dict] = Field(default_factory=list)
    history: list[dict] = Field(default_factory=list)
    ratings: dict[str, float] = Field(default_factory=dict)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global recommender
    init_db()
    recommender = BookRecommender()
    yield


app = FastAPI(title="Book Recommendation API", version="0.3.1", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials="*" not in CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _auth_response(user: dict) -> AuthResponse:
    token = create_access_token(user["id"], user["username"], user["email"])
    return AuthResponse(
        access_token=token,
        user={
            "id": user["id"],
            "email": user["email"],
            "username": user["username"],
            "display_name": user["display_name"],
        },
    )


@app.post("/auth/signup", response_model=AuthResponse)
def signup(body: SignupRequest):
    if get_user_by_email(str(body.email)):
        raise HTTPException(status_code=400, detail="Email already registered")
    if get_user_by_username(body.username):
        raise HTTPException(status_code=400, detail="Username already taken")

    display_name = body.display_name.strip() or body.username
    user = create_user(
        email=str(body.email),
        username=body.username,
        password_hash=hash_password(body.password),
        display_name=display_name,
    )
    return _auth_response(user)


@app.post("/auth/login", response_model=AuthResponse)
def login(body: LoginRequest):
    user_record = get_user_by_email(str(body.email))
    if not user_record or not verify_password(body.password, user_record["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    user = {
        "id": user_record["id"],
        "email": user_record["email"],
        "username": user_record["username"],
        "display_name": user_record["display_name"],
    }
    return _auth_response(user)


@app.get("/auth/me")
def me(current_user: dict = Depends(get_current_user)):
    return current_user


@app.get("/user/state")
def read_user_state(current_user: dict = Depends(get_current_user)):
    return get_user_state(current_user["id"])


@app.put("/user/state")
def write_user_state(
    body: UserStateRequest,
    current_user: dict = Depends(get_current_user),
):
    return save_user_state(
        current_user["id"],
        {
            "my_books": body.my_books,
            "wishlist": body.wishlist,
            "history": body.history,
            "ratings": body.ratings,
        },
    )


@app.get("/health")
def health():
    return {
        "status": "ok",
        "books_loaded": len(recommender.df) if recommender else 0,
        "collaborative_filtering": recommender.cf_enabled if recommender else False,
        "ratings_available": RATINGS_PATH.exists(),
        "auth_enabled": True,
    }


@app.get("/books/search")
def search_books(
    q: str = Query(..., min_length=1, description="Search query (title, author, genre, mood)"),
    limit: int = Query(20, ge=1, le=50),
    genre: str | None = Query(None, description="Filter by genre"),
):
    return recommender.search(q, limit=limit, genre=genre)


@app.get("/books")
def list_books(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort_by: str = Query("rating", pattern="^(rating|title)$"),
):
    return recommender.list_book_cards(limit=limit, offset=offset, sort_by=sort_by)


@app.get("/books/{book_id}")
def get_book(book_id: str):
    book = recommender.get_book(book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return book


@app.get("/books/{book_id}/similar")
def similar_books(
    book_id: str,
    limit: int = Query(10, ge=1, le=30),
):
    results = recommender.similar_to_book(book_id, limit=limit)
    if results is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return results


@app.get("/recommend")
def recommend(
    q: str = Query(..., min_length=1, description="Describe what kind of book you want"),
    limit: int = Query(10, ge=1, le=30),
):
    return recommender.recommend_by_query(q, limit=limit)


@app.post("/recommend/taste")
def recommend_taste(
    body: TasteRequest,
    current_user: dict | None = Depends(get_optional_user),
):
    ratings = [rating.model_dump() for rating in body.ratings]
    if not ratings and current_user:
        saved = get_user_state(current_user["id"]).get("ratings", {})
        ratings = [{"book_id": book_id, "rating": float(value)} for book_id, value in saved.items()]
    if not ratings:
        raise HTTPException(status_code=400, detail="Add at least one star rating first")
    return recommender.recommend_from_taste(ratings, limit=body.limit)


@app.post("/recommend/personalized")
def recommend_personalized(
    body: PersonalizedRequest,
    current_user: dict | None = Depends(get_optional_user),
):
    history_ids = body.history_ids
    ratings = [rating.model_dump() for rating in body.ratings]
    if current_user and not history_ids and not ratings:
        saved = get_user_state(current_user["id"])
        history_ids = [book.get("book_id") for book in saved.get("history", []) if book.get("book_id")]
        ratings = [
            {"book_id": book_id, "rating": float(value)}
            for book_id, value in saved.get("ratings", {}).items()
        ]
    return recommender.personalized_home(
        history_ids=history_ids,
        ratings=ratings,
        limit=body.limit,
    )


@app.get("/genres")
def genres(min_count: int = Query(50, ge=1)):
    return recommender.list_genres(min_count=min_count)


frontend_path = PROJECT_ROOT / "frontend"
if frontend_path.exists():
    @app.get("/")
    def serve_index():
        return FileResponse(frontend_path / "index.html")

    app.mount("/assets", StaticFiles(directory=str(frontend_path)), name="frontend-assets")

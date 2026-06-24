"""PostgreSQL persistence for users and saved library state."""

from __future__ import annotations

from typing import Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor

from config import DATABASE_URL


def get_connection():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def init_db() -> None:
    ddl = """
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        email VARCHAR(255) NOT NULL UNIQUE,
        username VARCHAR(32) NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        display_name VARCHAR(80) NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS user_state (
        user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        my_books JSONB NOT NULL DEFAULT '[]'::jsonb,
        wishlist JSONB NOT NULL DEFAULT '[]'::jsonb,
        history JSONB NOT NULL DEFAULT '[]'::jsonb,
        ratings JSONB NOT NULL DEFAULT '{}'::jsonb,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(ddl)
        connection.commit()


def create_user(
    email: str,
    username: str,
    password_hash: str,
    display_name: str,
) -> dict[str, Any]:
    normalized_email = email.lower().strip()
    normalized_username = username.strip()
    normalized_name = display_name.strip()
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users (email, username, password_hash, display_name)
                VALUES (%s, %s, %s, %s)
                RETURNING id, email, username, display_name
                """,
                (normalized_email, normalized_username, password_hash, normalized_name),
            )
            user = dict(cursor.fetchone())
            cursor.execute(
                "INSERT INTO user_state (user_id) VALUES (%s)",
                (user["id"],),
            )
        connection.commit()
    return user


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email.lower().strip(),),
            )
            row = cursor.fetchone()
            return dict(row) if row else None


def get_user_by_username(username: str) -> dict[str, Any] | None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM users WHERE username = %s",
                (username.strip(),),
            )
            row = cursor.fetchone()
            return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, email, username, display_name, created_at
                FROM users WHERE id = %s
                """,
                (user_id,),
            )
            row = cursor.fetchone()
            return dict(row) if row else None


def get_user_state(user_id: int) -> dict[str, Any]:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT my_books, wishlist, history, ratings
                FROM user_state WHERE user_id = %s
                """,
                (user_id,),
            )
            row = cursor.fetchone()
            if not row:
                return {
                    "my_books": [],
                    "wishlist": [],
                    "history": [],
                    "ratings": {},
                }
            return {
                "my_books": row["my_books"] or [],
                "wishlist": row["wishlist"] or [],
                "history": row["history"] or [],
                "ratings": row["ratings"] or {},
            }


def save_user_state(user_id: int, state: dict[str, Any]) -> dict[str, Any]:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO user_state (user_id, my_books, wishlist, history, ratings, updated_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT (user_id) DO UPDATE SET
                    my_books = EXCLUDED.my_books,
                    wishlist = EXCLUDED.wishlist,
                    history = EXCLUDED.history,
                    ratings = EXCLUDED.ratings,
                    updated_at = NOW()
                """,
                (
                    user_id,
                    Json(state.get("my_books", [])),
                    Json(state.get("wishlist", [])),
                    Json(state.get("history", [])),
                    Json(state.get("ratings", {})),
                ),
            )
        connection.commit()
    return get_user_state(user_id)

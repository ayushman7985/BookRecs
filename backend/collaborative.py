"""Item-based collaborative filtering using goodbooks-10k ratings."""

from __future__ import annotations

import pickle
from collections import defaultdict
from pathlib import Path

import pandas as pd

from config import CF_CACHE_PATH, RATINGS_PATH


class CollaborativeFilter:
  MIN_RATING = 4

  def __init__(self, ratings_path: Path | None = None, cache_path: Path | None = None):
    self.ratings_path = ratings_path or RATINGS_PATH
    self.cache_path = cache_path or CF_CACHE_PATH
    self.enabled = self.ratings_path.exists()
    self.book_to_users: dict[int, set[int]] = {}
    self.user_to_books: dict[int, dict[int, float]] = {}
    self.book_popularity: dict[int, int] = {}

    if self.enabled:
      self._load()

  def _load(self) -> None:
    if self._try_load_cache():
      return
    self._build_index()
    self._save_cache()

  def _try_load_cache(self) -> bool:
    if not self.cache_path.exists():
      return False
    try:
      ratings_mtime = self.ratings_path.stat().st_mtime
      with open(self.cache_path, "rb") as handle:
        cache = pickle.load(handle)
      if cache.get("ratings_mtime") != ratings_mtime:
        return False
      self.book_to_users = cache["book_to_users"]
      self.user_to_books = cache["user_to_books"]
      self.book_popularity = cache["book_popularity"]
      return True
    except (OSError, pickle.PickleError, KeyError):
      return False

  def _build_index(self) -> None:
    ratings = pd.read_csv(
      self.ratings_path,
      usecols=["user_id", "book_id", "rating"],
      dtype={"user_id": "int32", "book_id": "int32", "rating": "int8"},
    )
    liked = ratings[ratings["rating"] >= self.MIN_RATING]

    self.book_popularity = liked["book_id"].value_counts().astype(int).to_dict()

    for book_id, group in liked.groupby("book_id")["user_id"]:
      self.book_to_users[int(book_id)] = set(group.tolist())

    for user_id, group in liked.groupby("user_id"):
      self.user_to_books[int(user_id)] = {
        int(row.book_id): float(row.rating) for row in group.itertuples(index=False)
      }

  def _save_cache(self) -> None:
    cache = {
      "ratings_mtime": self.ratings_path.stat().st_mtime,
      "book_to_users": self.book_to_users,
      "user_to_books": self.user_to_books,
      "book_popularity": self.book_popularity,
    }
    with open(self.cache_path, "wb") as handle:
      pickle.dump(cache, handle, protocol=pickle.HIGHEST_PROTOCOL)

  def catalog_overlap(self, catalog_ids: set[str]) -> int:
    native_ids = {int(book_id) for book_id in catalog_ids if str(book_id).isdigit()}
    return len(native_ids & set(self.book_popularity))

  def recommend(
    self,
    user_ratings: dict[int, float],
    limit: int = 20,
    exclude: set[int] | None = None,
  ) -> list[tuple[int, float]]:
    if not self.enabled or not user_ratings:
      return []

    exclude = exclude or set()
    exclude |= set(user_ratings)

    scores: dict[int, float] = defaultdict(float)
    for book_id, user_rating in user_ratings.items():
      fans = self.book_to_users.get(book_id)
      if not fans:
        continue
      weight = max(user_rating - 2, 1.0)
      for user_id in fans:
        for other_book, other_rating in self.user_to_books.get(user_id, {}).items():
          if other_book in exclude:
            continue
          scores[other_book] += weight * other_rating

    ranked = sorted(scores.items(), key=lambda item: (-item[1], -self.book_popularity.get(item[0], 0)))
    return ranked[:limit]

  def similar_books(self, book_id: int, limit: int = 12) -> list[tuple[int, float]]:
    return self.recommend({book_id: 5.0}, limit=limit, exclude={book_id})

  def popular(self, limit: int = 12, exclude: set[int] | None = None) -> list[tuple[int, float]]:
    exclude = exclude or set()
    ranked = [
      (book_id, float(count))
      for book_id, count in sorted(self.book_popularity.items(), key=lambda item: -item[1])
      if book_id not in exclude
    ]
    return ranked[:limit]

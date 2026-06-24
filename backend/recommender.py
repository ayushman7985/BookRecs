import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from collaborative import CollaborativeFilter
from config import CACHE_PATH, DATA_PATH, RATINGS_PATH
from data import book_text, load_books, parse_genres


class BookRecommender:
    def __init__(self, data_path: Path | None = None, cache_path: Path | None = None):
        self.data_path = data_path or DATA_PATH
        self.cache_path = cache_path or CACHE_PATH
        self.df: pd.DataFrame
        self.vectorizer: TfidfVectorizer
        self.tfidf_matrix: np.ndarray
        self.cf: CollaborativeFilter
        self.cf_enabled = False
        self._load()
        self.cf = CollaborativeFilter()
        catalog_ids = set(self.df["bookId"].astype(str))
        self.cf_enabled = self.cf.enabled and self.cf.catalog_overlap(catalog_ids) > 0

    def _load(self) -> None:
        if self._try_load_cache():
            return
        self.df = load_books(self.data_path)
        self.df["search_text"] = self.df.apply(book_text, axis=1)
        self.vectorizer = TfidfVectorizer(
            max_features=20000,
            stop_words="english",
            ngram_range=(1, 2),
            min_df=2,
            sublinear_tf=True,
        )
        self.tfidf_matrix = self.vectorizer.fit_transform(self.df["search_text"])
        self._save_cache()

    def _try_load_cache(self) -> bool:
        if not self.cache_path.exists():
            return False
        try:
            with open(self.cache_path, "rb") as f:
                cache = pickle.load(f)
            if cache.get("data_mtime") != self.data_path.stat().st_mtime:
                return False
            self.df = cache["df"]
            self.vectorizer = cache["vectorizer"]
            self.tfidf_matrix = cache["tfidf_matrix"]
            return True
        except (OSError, pickle.PickleError, KeyError):
            return False

    def _save_cache(self) -> None:
        cache = {
            "data_mtime": self.data_path.stat().st_mtime,
            "df": self.df,
            "vectorizer": self.vectorizer,
            "tfidf_matrix": self.tfidf_matrix,
        }
        with open(self.cache_path, "wb") as f:
            pickle.dump(cache, f, protocol=pickle.HIGHEST_PROTOCOL)

    def _book_index(self, book_id: str) -> int | None:
        matches = self.df.index[self.df["bookId"].astype(str) == str(book_id)].tolist()
        return matches[0] if matches else None

    def _native_book_id(self, book_id: str) -> int | None:
        if str(book_id).isdigit():
            return int(book_id)
        return None

    def _has_valid_cover(self, row: pd.Series) -> bool:
        cover = row.get("coverImg")
        if pd.isna(cover) or not str(cover).strip():
            return False
        return "nophoto" not in str(cover).lower()

    def _format_book_by_native_id(self, native_id: int, score: float | None = None) -> dict | None:
        idx = self._book_index(str(native_id))
        if idx is None:
            return None
        row = self.df.iloc[idx]
        if not self._has_valid_cover(row):
            return None
        return self._format_book(row, score)

    def _format_book(self, row: pd.Series, score: float | None = None) -> dict:
        book = {
            "book_id": str(row["bookId"]),
            "title": str(row["title"]) if pd.notna(row.get("title")) else "Untitled",
            "author": str(row["author"]) if pd.notna(row.get("author")) else "Unknown Author",
            "genres": [str(genre) for genre in parse_genres(row.get("genres"))],
            "rating": float(row["rating"]) if pd.notna(row.get("rating")) else None,
            "cover_img": str(row["coverImg"]) if pd.notna(row.get("coverImg")) else None,
            "description": str(row["description"]) if pd.notna(row.get("description")) else None,
        }
        if score is not None:
            book["similarity"] = round(float(score), 4)
        return book

    def _format_book_card(self, row: pd.Series) -> dict:
        return {
            "book_id": str(row["bookId"]),
            "title": str(row["title"]) if pd.notna(row.get("title")) else "Untitled",
            "author": str(row["author"]) if pd.notna(row.get("author")) else "Unknown Author",
            "rating": float(row["rating"]) if pd.notna(row.get("rating")) else None,
            "cover_img": str(row["coverImg"]) if pd.notna(row.get("coverImg")) else None,
        }

    def get_book(self, book_id: str) -> dict | None:
        idx = self._book_index(book_id)
        if idx is None:
            return None
        return self._format_book(self.df.iloc[idx])

    def search(self, query: str, limit: int = 20, genre: str | None = None) -> list[dict]:
        if not query.strip():
            return []

        query_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self.tfidf_matrix).flatten()
        ranked = np.argsort(scores)[::-1]

        results: list[dict] = []
        for idx in ranked:
            if scores[idx] <= 0:
                continue
            row = self.df.iloc[idx]
            if genre and genre.lower() not in [g.lower() for g in parse_genres(row.get("genres"))]:
                continue
            results.append(self._format_book(row, scores[idx]))
            if len(results) >= limit:
                break
        return results

    def similar_to_book(self, book_id: str, limit: int = 10) -> list[dict] | None:
        idx = self._book_index(book_id)
        if idx is None:
            return None

        scores = cosine_similarity(self.tfidf_matrix[idx], self.tfidf_matrix).flatten()
        ranked = np.argsort(scores)[::-1]

        results: list[dict] = []
        for candidate in ranked:
            if candidate == idx:
                continue
            results.append(self._format_book(self.df.iloc[candidate], scores[candidate]))
            if len(results) >= limit:
                break
        return results

    def recommend_by_query(self, query: str, limit: int = 10) -> list[dict]:
        return self.search(query, limit=limit)

    def _content_from_rated_books(
        self,
        rated_books: list[dict],
        limit: int = 20,
        exclude_ids: set[str] | None = None,
    ) -> list[dict]:
        exclude_ids = exclude_ids or set()
        indices: list[int] = []
        weights: list[float] = []

        for item in rated_books:
            book_id = str(item.get("book_id", ""))
            if book_id in exclude_ids:
                continue
            idx = self._book_index(book_id)
            if idx is None:
                continue
            rating = float(item.get("rating", 3))
            indices.append(idx)
            weights.append(max(rating - 2, 0.5))

        if not indices:
            return []

        profile = np.average(self.tfidf_matrix[indices].toarray(), axis=0, weights=weights)
        scores = cosine_similarity(profile.reshape(1, -1), self.tfidf_matrix).flatten()
        ranked = np.argsort(scores)[::-1]

        results: list[dict] = []
        for idx in ranked:
            book_id = str(self.df.iloc[idx]["bookId"])
            if book_id in exclude_ids or idx in indices:
                continue
            if scores[idx] <= 0:
                continue
            results.append(self._format_book(self.df.iloc[idx], scores[idx]))
            if len(results) >= limit:
                break
        return results

    def recommend_from_taste(
        self,
        ratings: list[dict],
        limit: int = 20,
    ) -> list[dict]:
        if not ratings:
            return []

        exclude_ids = {str(item["book_id"]) for item in ratings if item.get("book_id")}
        native_ratings: dict[int, float] = {}
        for item in ratings:
            book_id = str(item.get("book_id", ""))
            native_id = self._native_book_id(book_id)
            if native_id is not None:
                native_ratings[native_id] = float(item.get("rating", 3))

        results: list[dict] = []
        if self.cf_enabled and native_ratings:
            for native_id, score in self.cf.recommend(native_ratings, limit=limit * 2):
                book = self._format_book_by_native_id(native_id, score)
                if book:
                    book["source"] = "collaborative"
                    results.append(book)
                if len(results) >= limit:
                    return results[:limit]

        content = self._content_from_rated_books(ratings, limit=limit, exclude_ids=exclude_ids)
        seen = {book["book_id"] for book in results}
        for book in content:
            if book["book_id"] not in seen:
                book["source"] = "content"
                results.append(book)
            if len(results) >= limit:
                break
        return results[:limit]

    def personalized_home(
        self,
        history_ids: list[str],
        ratings: list[dict],
        limit: int = 12,
    ) -> dict:
        exclude_ids = set(history_ids) | {str(item.get("book_id", "")) for item in ratings}

        for_you = self.recommend_from_taste(ratings, limit=limit) if ratings else []
        if not for_you and history_ids:
            for_you = self.similar_to_book(history_ids[0], limit=limit) or []
        if not for_you:
            for_you = self.list_book_cards(limit=limit, sort_by="rating")

        because_title = "Pick up where you left off"
        because_books: list[dict] = []
        anchor_id = history_ids[0] if history_ids else None
        if anchor_id:
            anchor = self.get_book(anchor_id)
            if anchor:
                because_title = f"Because you viewed {anchor['title']}"
                because_books = self.similar_to_book(anchor_id, limit=limit) or []
                native_id = self._native_book_id(anchor_id)
                if self.cf_enabled and native_id and len(because_books) < limit:
                    for native_other, score in self.cf.similar_books(native_id, limit=limit):
                        book = self._format_book_by_native_id(native_other, score)
                        if book and book["book_id"] not in {b["book_id"] for b in because_books}:
                            book["source"] = "collaborative"
                            because_books.append(book)
                        if len(because_books) >= limit:
                            break
        if not because_books:
            because_title = "Trending books to explore"
            because_books = self.list_book_cards(limit=limit, offset=12, sort_by="rating")

        popular: list[dict] = []
        if self.cf_enabled:
            exclude_native = {
                native_id
                for book_id in exclude_ids
                if (native_id := self._native_book_id(book_id)) is not None
            }
            for native_id, score in self.cf.popular(limit=limit * 2, exclude=exclude_native):
                book = self._format_book_by_native_id(native_id, score)
                if book:
                    book["source"] = "collaborative"
                    popular.append(book)
                if len(popular) >= limit:
                    break
        if not popular:
            popular = self.list_book_cards(limit=limit, sort_by="rating")

        return {
            "for_you": for_you[:limit],
            "because_you_liked": {
                "title": because_title,
                "anchor_book_id": anchor_id,
                "books": because_books[:limit],
            },
            "popular": popular[:limit],
            "cf_enabled": self.cf_enabled,
        }

    def list_genres(self, min_count: int = 50) -> list[dict]:
        counts: dict[str, int] = {}
        for value in self.df["genres"]:
            for genre in parse_genres(value):
                counts[genre] = counts.get(genre, 0) + 1
        return [
            {"genre": genre, "count": count}
            for genre, count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))
            if count >= min_count
        ]

    def list_book_cards(
        self,
        limit: int = 20,
        offset: int = 0,
        sort_by: str = "rating",
    ) -> list[dict]:
        if limit <= 0:
            return []

        df = self.df.copy()
        if sort_by == "rating":
            df = df.sort_values(by="rating", ascending=False, na_position="last")
        elif sort_by == "title":
            df = df.sort_values(by="title", ascending=True, na_position="last")

        results: list[dict] = []
        skipped = 0
        for _, row in df.iterrows():
            if not self._has_valid_cover(row):
                continue
            if skipped < offset:
                skipped += 1
                continue
            results.append(self._format_book_card(row))
            if len(results) >= limit:
                break
        return results

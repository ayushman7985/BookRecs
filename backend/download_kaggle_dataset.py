"""
Download and import a book recommendation dataset from Kaggle.

Supported datasets
------------------
goodreads-best (default)
    Goodreads Best Books Ever (~52k books, rich metadata).
    Best fit for this project's content-based recommender.
    https://www.kaggle.com/datasets/thedevastator/comprehensive-overview-of-52478-goodreads-best-b

goodbooks-10k
    10k popular books with ~6M user ratings (collaborative filtering).
    Also exports ratings.csv for future user-based models.
    https://www.kaggle.com/datasets/zygmunt/goodbooks-10k

Setup (one time)
----------------
1. Create a Kaggle account: https://www.kaggle.com
2. Authenticate (pick one):
   - Recommended: run `kaggle auth login` in your terminal
   - Or create an API token at https://www.kaggle.com/settings/api and save it as
     %USERPROFILE%\\.kaggle\\kaggle.json (legacy) or set KAGGLE_API_TOKEN

Usage
-----
    python backend/download_kaggle_dataset.py
    python backend/download_kaggle_dataset.py --dataset goodbooks-10k --force
    python backend/download_kaggle_dataset.py --dataset goodbooks-10k --source github --force
"""

from __future__ import annotations

import argparse
import io
import shutil
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from config import DATA_PATH, PROJECT_ROOT

RAW_DIR = PROJECT_ROOT / "data" / "kaggle_raw"

DATASETS = {
    "goodreads-best": "thedevastator/comprehensive-overview-of-52478-goodreads-best-b",
    "goodbooks-10k": "zygmunt/goodbooks-10k",
}

GOODBOOKS_10K_GITHUB_ZIP = (
    "https://github.com/zygmuntz/goodbooks-10k/releases/download/v1.0/goodbooks-10k.zip"
)


def _require_kaggle():
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi
    except ImportError as exc:
        raise SystemExit(
            "Kaggle package not installed. Run: pip install kaggle"
        ) from exc

    api = KaggleApi()
    try:
        api.authenticate()
    except OSError as exc:
        raise SystemExit(
            "Kaggle credentials not found.\n"
            "Run: kaggle auth login\n"
            "Or create a token at https://www.kaggle.com/settings/api"
        ) from exc
    return api


def download_dataset(slug: str, dest: Path) -> Path:
    api = _require_kaggle()
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {slug} from Kaggle ...")
    try:
        api.dataset_download_files(slug, path=str(dest), unzip=True, quiet=False)
    except Exception as exc:
        message = str(exc).lower()
        if "authentication" in message or "credential" in message or "401" in message:
            raise SystemExit(
                "Kaggle authentication failed.\n"
                "Run this in your terminal, then retry:\n"
                "  kaggle auth login\n"
                "Or use the GitHub mirror for goodbooks-10k:\n"
                "  python backend/download_kaggle_dataset.py --dataset goodbooks-10k --source github --force"
            ) from exc
        raise
    return dest


def download_goodbooks_10k_github(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    print(f"Downloading goodbooks-10k from GitHub ...")
    print(f"  {GOODBOOKS_10K_GITHUB_ZIP}")
    with urllib.request.urlopen(GOODBOOKS_10K_GITHUB_ZIP, timeout=120) as response:
        with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
            archive.extractall(dest)
    return dest


def _find_csv(directory: Path, hints: tuple[str, ...]) -> Path:
    csv_files = sorted(directory.rglob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {directory}")

    for hint in hints:
        for path in csv_files:
            if hint.lower() in path.name.lower():
                return path
    return csv_files[0]


def import_goodreads_best(raw_dir: Path, output_path: Path) -> None:
    source = _find_csv(
        raw_dir,
        ("best_books", "books_1", "goodreads", "books"),
    )
    print(f"Using source file: {source.name}")
    shutil.copy2(source, output_path)


def import_goodbooks_10k(raw_dir: Path, output_path: Path) -> pd.DataFrame:
    books_path = raw_dir / "books.csv"
    book_tags_path = raw_dir / "book_tags.csv"
    tags_path = raw_dir / "tags.csv"
    ratings_path = raw_dir / "ratings.csv"

    for path in (books_path, book_tags_path, tags_path):
        if not path.exists():
            raise FileNotFoundError(f"Expected file missing after download: {path}")

    books = pd.read_csv(books_path)
    book_tags = pd.read_csv(book_tags_path)
    tags = pd.read_csv(tags_path)

    tagged = book_tags.merge(tags, on="tag_id", how="left")
    tagged = tagged.sort_values(["goodreads_book_id", "count"], ascending=[True, False])
    top_tags = (
        tagged.groupby("goodreads_book_id")["tag_name"]
        .apply(lambda names: list(names.head(8)))
        .reset_index(name="genres")
    )

    merged = books.merge(top_tags, on="goodreads_book_id", how="left")
    merged["genres"] = merged["genres"].apply(
        lambda value: str(value) if isinstance(value, list) else "[]"
    )
    merged["description"] = (
        merged["title"].fillna("")
        + ". "
        + merged["authors"].fillna("Unknown author")
        + "."
    )

    output = pd.DataFrame(
        {
            "bookId": merged["book_id"].astype(str),
            "title": merged["title"],
            "series": None,
            "author": merged["authors"],
            "rating": merged["average_rating"],
            "description": merged["description"],
            "language": merged.get("language_code"),
            "isbn": merged.get("isbn"),
            "genres": merged["genres"],
            "coverImg": merged.get("image_url"),
            "numRatings": merged.get("ratings_count"),
        }
    )
    output.to_csv(output_path, index=False)
    print(f"Wrote {len(output):,} books to {output_path}")

    if ratings_path.exists():
        ratings_dest = PROJECT_ROOT / "data" / "ratings.csv"
        shutil.copy2(ratings_path, ratings_dest)
        ratings = pd.read_csv(ratings_dest)
        print(f"Also saved {len(ratings):,} ratings to {ratings_dest}")

    return output


def clear_recommender_cache() -> None:
    cache_path = PROJECT_ROOT / "data" / "recommender_cache.pkl"
    if cache_path.exists():
        cache_path.unlink()
        print("Cleared recommender cache.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import a Kaggle book dataset")
    parser.add_argument(
        "--dataset",
        choices=list(DATASETS),
        default="goodreads-best",
        help="Which Kaggle dataset to import (default: goodreads-best)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DATA_PATH,
        help=f"Output CSV path (default: {DATA_PATH})",
    )
    parser.add_argument(
        "--source",
        choices=("kaggle", "github"),
        default="kaggle",
        help="Download source (github works for goodbooks-10k without Kaggle login)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing output file",
    )
    args = parser.parse_args()

    if args.output.exists() and not args.force:
        raise SystemExit(
            f"{args.output} already exists. Use --force to overwrite, "
            "or back up the file first."
        )

    slug = DATASETS[args.dataset]
    raw_dir = RAW_DIR / args.dataset
    if raw_dir.exists():
        shutil.rmtree(raw_dir)

    if args.source == "github":
        if args.dataset != "goodbooks-10k":
            raise SystemExit("--source github is only supported for goodbooks-10k")
        download_goodbooks_10k_github(raw_dir)
    else:
        download_dataset(slug, raw_dir)

    args.output.parent.mkdir(parents=True, exist_ok=True)

    if args.dataset == "goodreads-best":
        import_goodreads_best(raw_dir, args.output)
        df = pd.read_csv(args.output)
        print(f"Wrote {len(df):,} books to {args.output}")
    else:
        import_goodbooks_10k(raw_dir, args.output)

    clear_recommender_cache()
    print("Done. Restart the API server to load the new dataset.")


if __name__ == "__main__":
    main()

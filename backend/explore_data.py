"""
Explore the book dataset.

Dataset: Goodreads "Best Books Ever" (Kaggle or Zenodo)
Kaggle: python backend/download_kaggle_dataset.py
Zenodo: https://zenodo.org/records/4265096
File: data/books.csv

Key columns: title, author, genres, description
"""

from pathlib import Path

import pandas as pd

from config import DATA_PATH
from data import load_books

KEY_COLUMNS = ["title", "author", "genres", "description"]


def explore(df: pd.DataFrame) -> None:
    print("=" * 60)
    print("BOOK DATASET EXPLORATION")
    print("=" * 60)

    print(f"\n1. Number of books: {len(df)}")

    print("\n2. Column names:")
    for col in df.columns:
        print(f"   - {col}")

    print("\n3. First 5 rows (key columns):")
    display_cols = [c for c in KEY_COLUMNS if c in df.columns]
    print(df[display_cols].head().to_string())

    print("\n4. Missing values per column:")
    missing = df.isnull().sum()
    for col, count in missing.items():
        print(f"   {col}: {count}")


if __name__ == "__main__":
    books = load_books()
    explore(books)

from pathlib import Path

import ast

import pandas as pd

from config import DATA_PATH


def parse_genres(value) -> list[str]:
    if pd.isna(value) or not str(value).strip():
        return []
    try:
        parsed = ast.literal_eval(str(value))
        if isinstance(parsed, list):
            return [str(g) for g in parsed]
    except (ValueError, SyntaxError):
        pass
    return [g.strip() for g in str(value).split(",") if g.strip()]


def load_books(path: Path | None = None) -> pd.DataFrame:
    data_path = path or DATA_PATH
    if not data_path.exists():
        raise FileNotFoundError(
            f"Dataset not found at {data_path}. "
            "Run: python backend/download_kaggle_dataset.py"
        )
    return pd.read_csv(data_path)


def book_text(row: pd.Series) -> str:
    genres = " ".join(parse_genres(row.get("genres")))
    description = row.get("description")
    if pd.isna(description):
        description = ""
    return f"{genres} {description}".strip()

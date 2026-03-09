from __future__ import annotations

import os


DEFAULT_DATABASE_URL = "sqlite:///./data/amazon_selection.db"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)

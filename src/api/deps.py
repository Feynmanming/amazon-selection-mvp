from __future__ import annotations

from functools import lru_cache
from typing import Generator

from sqlalchemy.orm import Session, sessionmaker

from src.db.config import get_database_url
from src.db.session import build_engine, build_session_factory


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker:
    engine = build_engine(get_database_url())
    return build_session_factory(engine)


def get_db_session() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()

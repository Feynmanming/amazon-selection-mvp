from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_mock_engine

from src.db.base import Base
from src.db import models  # noqa: F401


PROJECT_ROOT = Path(__file__).resolve().parents[2]
VALIDATION_DB_PATH = PROJECT_ROOT / "data" / "alembic_validation.db"
POSTGRES_SQL_PATH = PROJECT_ROOT / "data" / "alembic_postgres_offline.sql"
POSTGRES_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/amazon_selection"
SQLITE_URL = f"sqlite:///./data/{VALIDATION_DB_PATH.name}"


def run_command(args: list[str], *, database_url: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url
    subprocess.run(args, cwd=PROJECT_ROOT, env=env, check=True)


def main() -> None:
    if VALIDATION_DB_PATH.exists():
        VALIDATION_DB_PATH.unlink()
    if POSTGRES_SQL_PATH.exists():
        POSTGRES_SQL_PATH.unlink()

    run_command([sys.executable, "-m", "alembic", "upgrade", "head"], database_url=SQLITE_URL)
    run_command([sys.executable, "-m", "alembic", "downgrade", "base"], database_url=SQLITE_URL)
    run_command([sys.executable, "-m", "alembic", "upgrade", "head"], database_url=SQLITE_URL)

    env = os.environ.copy()
    env["DATABASE_URL"] = POSTGRES_URL
    with POSTGRES_SQL_PATH.open("w", encoding="utf-8") as handle:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=handle,
            check=True,
        )

    statements: list[str] = []
    engine = create_mock_engine(
        POSTGRES_URL,
        lambda sql, *multiparams, **params: statements.append(str(sql.compile(dialect=engine.dialect))),
    )
    Base.metadata.create_all(engine)

    checks = {
        "sqlite_validation_db": str(VALIDATION_DB_PATH),
        "postgres_offline_sql": str(POSTGRES_SQL_PATH),
        "compiled_statement_count": len(statements),
        "has_jsonb": any("JSONB" in stmt for stmt in statements),
        "has_bigserial": any("BIGSERIAL" in stmt for stmt in statements),
        "has_timestamptz": any("TIMESTAMP WITH TIME ZONE" in stmt for stmt in statements),
    }

    print("Migration validation passed.")
    for key, value in checks.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()

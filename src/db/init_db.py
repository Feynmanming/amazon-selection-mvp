from __future__ import annotations

import argparse

from sqlalchemy import select

from src.db import Base
from src.db.config import get_database_url
from src.db.models import Product
from src.db.seed import DEFAULT_SHEET, DEFAULT_WORKBOOK, prepare_rows, seed_database
from src.db.session import build_engine, build_session_factory


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize the local database for development.")
    parser.add_argument("--with-seed", action="store_true", help="Insert seed data after creating tables.")
    parser.add_argument("--allow-existing", action="store_true", help="Allow seeding into a non-empty database.")
    parser.add_argument("--excel-path", default=str(DEFAULT_WORKBOOK), help="Excel workbook path used by the seed script.")
    parser.add_argument("--sheet-name", default=DEFAULT_SHEET, help="Worksheet name used by the seed script.")
    parser.add_argument("--limit", type=int, default=None, help="Optional row limit for seed import.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    database_url = get_database_url()
    engine = build_engine(database_url)

    Base.metadata.create_all(engine)
    print(f"Database initialized: {database_url}")

    if not args.with_seed:
        return

    session_factory = build_session_factory(engine)
    prepared_rows = prepare_rows(args.excel_path, args.sheet_name, limit=args.limit)

    with session_factory() as session:
        existing_products = session.scalar(select(Product.id).limit(1))
        if existing_products and not args.allow_existing:
            raise SystemExit(
                "Database already contains products. Re-run with --allow-existing if you want to append seed data."
            )
        if existing_products and args.allow_existing:
            print("Database already contains products. Skipping seed import.")
            return
        result = seed_database(session, prepared_rows)
        session.commit()

    print("Seed completed.")
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()

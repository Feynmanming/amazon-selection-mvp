from __future__ import annotations

import argparse

from src.db.config import get_database_url
from src.db.session import build_engine, build_session_factory
from src.tasks.executor import execute_pending_task_runs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Execute pending MVP task runs")
    parser.add_argument("--limit", type=int, default=1, help="How many pending scan tasks to execute.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    engine = build_engine(get_database_url())
    session_factory = build_session_factory(engine)
    results = execute_pending_task_runs(session_factory, limit=args.limit)
    if not results:
        print("No pending scan tasks.")
        return

    for result in results:
        print(
            "task_run_id={task_run_id} status={status} total={total_count} success={success_count} "
            "raw_scans={raw_scan_records} products={processed_products} push_batch_id={push_batch_id}".format(
                **result
            )
        )


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.config import get_database_url
from src.db.enums import TaskStatus, TaskType, preferred_scan_source_types
from src.db.models import RuleConfigVersion, TaskRun
from src.db.queries import create_scan_task_run
from src.db.session import build_engine, build_session_factory
from src.tasks.executor import execute_task_run


@dataclass
class SchedulerRunResult:
    scan_date: str
    scan_time: str
    due_now: bool
    created_task_run_id: Optional[int]
    executed_task_run_id: Optional[int]
    created: bool
    executed: bool
    skipped_reason: Optional[str]


def run_scheduler_cycle(
    session_factory,
    *,
    execute: bool,
    allow_early: bool = False,
    now: Optional[datetime] = None,
) -> SchedulerRunResult:
    current_time = now or datetime.now().astimezone()
    with session_factory() as session:
        return _run_scheduler_cycle(session, execute=execute, allow_early=allow_early, now=current_time)


def _run_scheduler_cycle(
    session: Session,
    *,
    execute: bool,
    allow_early: bool,
    now: datetime,
) -> SchedulerRunResult:
    rule = session.scalar(
        select(RuleConfigVersion)
        .where(RuleConfigVersion.is_active.is_(True))
        .order_by(RuleConfigVersion.updated_at.desc())
        .limit(1)
    )
    if rule is None:
        return SchedulerRunResult(
            scan_date=now.date().isoformat(),
            scan_time="09:00",
            due_now=False,
            created_task_run_id=None,
            executed_task_run_id=None,
            created=False,
            executed=False,
            skipped_reason="no_active_rule_config",
        )

    scheduled_time = _parse_scan_time(rule.scan_time)
    due_now = allow_early or now.timetz().replace(tzinfo=None) >= scheduled_time
    scan_date = now.date().isoformat()
    task_name = f"daily_scan_{scan_date}"

    existing_task = session.scalar(
        select(TaskRun)
        .where(TaskRun.task_type == TaskType.SCAN, TaskRun.task_name == task_name)
        .order_by(TaskRun.created_at.desc())
        .limit(1)
    )
    if existing_task is not None:
        executed_task_id = None
        executed_flag = False
        if execute and existing_task.status in {TaskStatus.PENDING, TaskStatus.FAILED}:
            result = execute_task_run(session, existing_task.id)
            executed_task_id = int(result["task_run_id"])
            executed_flag = True
        return SchedulerRunResult(
            scan_date=scan_date,
            scan_time=scheduled_time.strftime("%H:%M"),
            due_now=due_now,
            created_task_run_id=existing_task.id,
            executed_task_run_id=executed_task_id,
            created=False,
            executed=executed_flag,
            skipped_reason="already_scheduled",
        )

    if not due_now:
        return SchedulerRunResult(
            scan_date=scan_date,
            scan_time=scheduled_time.strftime("%H:%M"),
            due_now=False,
            created_task_run_id=None,
            executed_task_run_id=None,
            created=False,
            executed=False,
            skipped_reason="before_scan_time",
        )

    source_types = preferred_scan_source_types(rule.enabled_source_types)
    created = create_scan_task_run(
        session,
        source_types=source_types,
        force=False,
        task_name=task_name,
        trigger="scheduler",
        payload_extra={
            "schedule_date": scan_date,
            "schedule_time": scheduled_time.strftime("%H:%M"),
        },
    )
    session.commit()
    created_task_run_id = int(created["task_run_id"])

    executed_task_run_id = None
    executed_flag = False
    if execute:
        result = execute_task_run(session, created_task_run_id)
        executed_task_run_id = int(result["task_run_id"])
        executed_flag = True

    return SchedulerRunResult(
        scan_date=scan_date,
        scan_time=scheduled_time.strftime("%H:%M"),
        due_now=True,
        created_task_run_id=created_task_run_id,
        executed_task_run_id=executed_task_run_id,
        created=True,
        executed=executed_flag,
        skipped_reason=None,
    )


def _parse_scan_time(value: Optional[str]) -> time:
    if not value:
        return time(hour=9, minute=0)
    hour_text, minute_text = value.split(":", 1)
    return time(hour=int(hour_text), minute=int(minute_text))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run daily scan scheduler for MVP")
    parser.add_argument("--execute", action="store_true", help="Execute the created daily scan task immediately.")
    parser.add_argument("--allow-early", action="store_true", help="Ignore scan_time and create the task now.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    engine = build_engine(get_database_url())
    session_factory = build_session_factory(engine)
    result = run_scheduler_cycle(
        session_factory,
        execute=args.execute,
        allow_early=args.allow_early,
    )
    print(
        "scan_date={scan_date} scan_time={scan_time} due_now={due_now} created={created} "
        "executed={executed} created_task_run_id={created_task_run_id} "
        "executed_task_run_id={executed_task_run_id} skipped_reason={skipped_reason}".format(
            **result.__dict__
        )
    )


if __name__ == "__main__":
    main()

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import (
    ApiEnvelope,
    Pagination,
    SchedulerRunPayload,
    TaskRunExecutionListPayload,
    TaskRunExecutionPayload,
    TaskRunListItem,
    TaskRunListPayload,
    TaskRunTriggerPayload,
    TaskScanRunRequest,
)
from src.db.config import get_database_url
from src.db.enums import SourceType, TaskStatus, TaskType, preferred_scan_source_types
from src.db.models import TaskRun
from src.db.queries import create_scan_task_run, fetch_task_runs_page, retry_task_run
from src.db.session import build_engine, build_session_factory
from src.tasks.executor import execute_task_run
from src.tasks.scheduler import run_scheduler_cycle

router = APIRouter(prefix="/api/v1/tasks", tags=["tasks"])


@router.get("", response_model=ApiEnvelope)
def list_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    task_type: Optional[str] = Query(default=None),
    status_value: Optional[str] = Query(default=None, alias="status"),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    if task_type:
        _parse_task_type(task_type)
    if status_value:
        _parse_task_status(status_value)

    items, total = fetch_task_runs_page(
        session,
        page=page,
        page_size=page_size,
        task_type=task_type,
        status=status_value,
    )
    payload = TaskRunListPayload(
        items=[TaskRunListItem.model_validate(item) for item in items],
        pagination=Pagination(page=page, page_size=page_size, total=total),
    )
    return ApiEnvelope(data=payload)


@router.post("/scan/run", response_model=ApiEnvelope)
def run_scan_task(
    body: TaskScanRunRequest,
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    source_types = preferred_scan_source_types(body.source_types)
    for source_type in source_types:
        _parse_source_type(source_type)

    result = create_scan_task_run(session, source_types=source_types, force=body.force)
    session.commit()
    return ApiEnvelope(data=TaskRunTriggerPayload.model_validate(result))


@router.post("/scheduler/run", response_model=ApiEnvelope)
def run_scheduler(
    execute: bool = Query(default=True),
    allow_early: bool = Query(default=False),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    del session
    session_factory = build_session_factory(build_engine(get_database_url()))
    result = run_scheduler_cycle(session_factory, execute=execute, allow_early=allow_early)
    return ApiEnvelope(data=SchedulerRunPayload.model_validate(result.__dict__))


@router.post("/{task_run_id}/retry", response_model=ApiEnvelope)
def retry_task(
    task_run_id: int,
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    result = retry_task_run(session, task_run_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": 40421, "message": "task run not found"},
        )
    session.commit()
    return ApiEnvelope(data=TaskRunTriggerPayload.model_validate(result))


@router.post("/execute-pending", response_model=ApiEnvelope)
def execute_pending_tasks(
    limit: int = Query(1, ge=1, le=20),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    pending_ids = [
        row[0]
        for row in session.execute(
            select(TaskRun.id)
            .where(TaskRun.task_type == TaskType.SCAN, TaskRun.status == TaskStatus.PENDING)
            .order_by(TaskRun.created_at.asc())
            .limit(limit)
        ).all()
    ]

    items = []
    for task_run_id in pending_ids:
        items.append(TaskRunExecutionPayload.model_validate(execute_task_run(session, task_run_id)))

    return ApiEnvelope(data=TaskRunExecutionListPayload(items=items))


@router.post("/{task_run_id}/execute", response_model=ApiEnvelope)
def execute_task(
    task_run_id: int,
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    try:
        result = execute_task_run(session, task_run_id)
    except ValueError as exc:
        message = str(exc)
        if "not found" in message:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": 40422, "message": message},
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": 40911, "message": message},
        ) from exc
    return ApiEnvelope(data=TaskRunExecutionPayload.model_validate(result))


def _parse_task_type(value: str) -> TaskType:
    try:
        return TaskType(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": 40031, "message": "invalid task_type"},
        ) from exc


def _parse_task_status(value: str) -> TaskStatus:
    try:
        return TaskStatus(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": 40032, "message": "invalid status"},
        ) from exc


def _parse_source_type(value: str) -> SourceType:
    try:
        return SourceType(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": 40033, "message": "invalid source_type"},
        ) from exc

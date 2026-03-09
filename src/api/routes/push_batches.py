from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import (
    ApiEnvelope,
    Pagination,
    PushBatchDetailPayload,
    PushBatchListItem,
    PushBatchListPayload,
)
from src.db.queries import fetch_push_batch_detail, fetch_push_batches_page

router = APIRouter(prefix="/api/v1/push-batches", tags=["push-batches"])


@router.get("", response_model=ApiEnvelope)
def list_push_batches(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    batch_date: Optional[date] = Query(default=None),
    channel: Optional[str] = Query(default=None),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    items, total = fetch_push_batches_page(
        session,
        page=page,
        page_size=page_size,
        batch_date=batch_date,
        channel=channel,
    )
    payload = PushBatchListPayload(
        items=[PushBatchListItem.model_validate(item) for item in items],
        pagination=Pagination(page=page, page_size=page_size, total=total),
    )
    return ApiEnvelope(data=payload)


@router.get("/{batch_id}", response_model=ApiEnvelope)
def get_push_batch_detail(batch_id: int, session: Session = Depends(get_db_session)) -> ApiEnvelope:
    result = fetch_push_batch_detail(session, batch_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": 40411, "message": "push batch not found"},
        )
    return ApiEnvelope(data=PushBatchDetailPayload.model_validate(result))


@router.post("/{batch_id}/resend", response_model=ApiEnvelope)
def resend_push_batch(batch_id: int, session: Session = Depends(get_db_session)) -> ApiEnvelope:
    result = fetch_push_batch_detail(session, batch_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": 40411, "message": "push batch not found"},
        )
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail={"code": 50101, "message": "resend pipeline is not implemented in MVP yet"},
    )

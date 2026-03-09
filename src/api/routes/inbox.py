from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import ApiEnvelope, InboxListPayload, InboxReadPayload, InboxItemPayload
from src.db.queries import fetch_system_inbox, mark_push_item_read

router = APIRouter(prefix="/api/v1/inbox", tags=["inbox"])


@router.get("", response_model=ApiEnvelope)
def list_inbox_items(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    payload = fetch_system_inbox(session, unread_only=unread_only, limit=limit)
    return ApiEnvelope(
        data=InboxListPayload(
            items=[InboxItemPayload.model_validate(item) for item in payload["items"]],
            unread_count=payload["unread_count"],
        )
    )


@router.post("/items/{item_id}/read", response_model=ApiEnvelope)
def mark_inbox_item_read(item_id: int, session: Session = Depends(get_db_session)) -> ApiEnvelope:
    result = mark_push_item_read(session, item_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": 40431, "message": "inbox item not found"},
        )
    session.commit()
    return ApiEnvelope(data=InboxReadPayload.model_validate(result))

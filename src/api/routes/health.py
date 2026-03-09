from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import ApiEnvelope, HealthPayload
from src.db.queries import ping_database

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=ApiEnvelope)
def health_check(session: Session = Depends(get_db_session)) -> ApiEnvelope:
    try:
        ping_database(session)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": 50301, "message": f"database unavailable: {exc.__class__.__name__}"},
        ) from exc

    return ApiEnvelope(data=HealthPayload(status="ok", database="up"))

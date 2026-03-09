from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import ApiEnvelope, DashboardOverviewPayload
from src.db.queries import fetch_dashboard_overview

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=ApiEnvelope)
def get_dashboard_overview(session: Session = Depends(get_db_session)) -> ApiEnvelope:
    result = fetch_dashboard_overview(session)
    return ApiEnvelope(data=DashboardOverviewPayload.model_validate(result))

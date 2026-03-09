from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import (
    ApiEnvelope,
    DecisionListItem,
    DecisionListPayload,
    Pagination,
    ProductDecisionCreateRequest,
)
from src.db.enums import DecisionResult
from src.db.queries import create_product_decision, fetch_decisions_page

router = APIRouter(tags=["decisions"])


@router.get("/api/v1/decisions", response_model=ApiEnvelope)
def list_decisions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    decision_result: Optional[str] = Query(default=None),
    operator_name: Optional[str] = Query(default=None),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    items, total = fetch_decisions_page(
        session,
        page=page,
        page_size=page_size,
        decision_result=decision_result,
        operator_name=operator_name,
        date_from=date_from,
        date_to=date_to,
    )
    payload = DecisionListPayload(
        items=[DecisionListItem.model_validate(item) for item in items],
        pagination=Pagination(page=page, page_size=page_size, total=total),
    )
    return ApiEnvelope(data=payload)


@router.post("/api/v1/products/{product_id}/decisions", response_model=ApiEnvelope)
def create_decision(
    product_id: int,
    body: ProductDecisionCreateRequest,
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    try:
        decision_result = DecisionResult(body.decision_result)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": 40021, "message": "invalid decision_result"},
        ) from exc

    if decision_result == DecisionResult.REJECT and not body.reason_tags:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": 40022, "message": "reject requires at least one reason tag"},
        )
    if decision_result == DecisionResult.RECOMMEND and not body.reason_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": 40023, "message": "recommend requires reason_text"},
        )

    result = create_product_decision(
        session,
        product_id=product_id,
        decision_stage=body.decision_stage,
        decision_result=decision_result,
        reason_tags=body.reason_tags,
        reason_text=body.reason_text,
        operator_name=body.operator_name,
    )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": 40401, "message": "product not found"},
        )

    session.commit()
    return ApiEnvelope(data=DecisionListItem.model_validate(result))

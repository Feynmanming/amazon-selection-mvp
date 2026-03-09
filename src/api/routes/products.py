from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import ApiEnvelope, Pagination, ProductDetailPayload, ProductListItem, ProductListPayload
from src.db.queries import fetch_product_detail, fetch_products_page

router = APIRouter(prefix="/api/v1/products", tags=["products"])


@router.get("", response_model=ApiEnvelope)
def list_products(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    grade: Optional[str] = Query(default=None),
    is_priority: Optional[bool] = Query(default=None),
    trend_conflict: Optional[bool] = Query(default=None),
    session: Session = Depends(get_db_session),
) -> ApiEnvelope:
    items, total = fetch_products_page(
        session,
        page=page,
        page_size=page_size,
        status=status,
        category=category,
        grade=grade,
        is_priority=is_priority,
        trend_conflict=trend_conflict,
    )
    payload = ProductListPayload(
        items=[ProductListItem.model_validate(item) for item in items],
        pagination=Pagination(page=page, page_size=page_size, total=total),
    )
    return ApiEnvelope(data=payload)


@router.get("/{product_id}", response_model=ApiEnvelope)
def get_product_detail(product_id: int, session: Session = Depends(get_db_session)) -> ApiEnvelope:
    detail = fetch_product_detail(session, product_id)
    if not detail:
        raise HTTPException(status_code=404, detail={"code": 40401, "message": "product not found"})
    return ApiEnvelope(data=ProductDetailPayload.model_validate(detail))

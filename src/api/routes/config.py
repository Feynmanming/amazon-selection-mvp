from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.api.deps import get_db_session
from src.api.schemas import (
    ApiEnvelope,
    AmazonFeeSchedulePayload,
    CategoryGateListPayload,
    CategoryGateRulePayload,
    CostParameterDetailPayload,
    CostParameterPayload,
    RuleConfigPayload,
)
from src.db.queries import (
    fetch_active_cost_parameters,
    fetch_active_rule_config,
    fetch_category_gate_rules,
)

router = APIRouter(prefix="/api/v1/config", tags=["config"])


@router.get("/rules", response_model=ApiEnvelope)
def get_active_rules(session: Session = Depends(get_db_session)) -> ApiEnvelope:
    result = fetch_active_rule_config(session)
    payload = RuleConfigPayload.model_validate(result) if result else None
    return ApiEnvelope(data=payload)


@router.get("/category-gates", response_model=ApiEnvelope)
def get_category_gates(session: Session = Depends(get_db_session)) -> ApiEnvelope:
    items = fetch_category_gate_rules(session)
    payload = CategoryGateListPayload(items=[CategoryGateRulePayload.model_validate(item) for item in items])
    return ApiEnvelope(data=payload)


@router.get("/cost-parameters", response_model=ApiEnvelope)
def get_cost_parameters(session: Session = Depends(get_db_session)) -> ApiEnvelope:
    result = fetch_active_cost_parameters(session)
    payload = CostParameterDetailPayload(
        current_cost_parameters=(
            CostParameterPayload.model_validate(result["current_cost_parameters"])
            if result.get("current_cost_parameters")
            else None
        ),
        active_fee_schedule=(
            AmazonFeeSchedulePayload.model_validate(result["active_fee_schedule"])
            if result.get("active_fee_schedule")
            else None
        ),
    )
    return ApiEnvelope(data=payload)

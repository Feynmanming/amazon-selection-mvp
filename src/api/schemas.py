from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class ApiEnvelope(BaseModel):
    code: int = 0
    message: str = "ok"
    data: Any


class Pagination(BaseModel):
    page: int
    page_size: int
    total: int


class HealthPayload(BaseModel):
    status: str
    database: str


class DashboardOverviewPayload(BaseModel):
    today_scanned: int
    today_blocked: int
    today_validated: int
    today_trend_checked: int
    today_pushed: int
    unread_push_items: int
    trend_conflicts: int
    pending_manual_reviews: int


class ProductListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asin: str
    title: str
    category: Optional[str] = None
    brand: Optional[str] = None
    price: Optional[Decimal] = None
    currency: str
    primary_keyword: Optional[str] = None
    current_status: str
    is_priority: bool
    first_seen_at: datetime
    last_seen_at: datetime
    monthly_sales: Optional[int] = None
    sales_growth: Optional[Decimal] = None
    search_volume: Optional[int] = None
    search_trend: Optional[str] = None
    google_trend_direction: Optional[str] = None
    trend_conflict_flag: Optional[bool] = None
    estimated_gross_margin: Optional[Decimal] = None
    margin_confidence: Optional[str] = None
    total_score: Optional[Decimal] = None
    grade: Optional[str] = None


class ProductListPayload(BaseModel):
    items: list[ProductListItem]
    pagination: Pagination


class ProductDecisionItem(BaseModel):
    id: int
    product_id: int
    decision_stage: str
    decision_result: str
    reason_tags: list[str]
    reason_text: Optional[str] = None
    operator_name: str
    decided_at: datetime


class ProductDetailPayload(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asin: str
    title: str
    category: Optional[str] = None
    brand: Optional[str] = None
    price: Optional[Decimal] = None
    currency: str
    primary_keyword: Optional[str] = None
    source_type: Optional[str] = None
    source_value: Optional[str] = None
    first_seen_at: datetime
    last_seen_at: datetime
    current_status: str
    is_priority: bool
    latest_validation: Optional[dict[str, Any]] = None
    latest_google_trend: Optional[dict[str, Any]] = None
    latest_cost_estimate: Optional[dict[str, Any]] = None
    latest_score: Optional[dict[str, Any]] = None
    recent_decisions: list[ProductDecisionItem]


class ProductDecisionCreateRequest(BaseModel):
    decision_stage: str
    decision_result: str
    reason_tags: list[str] = Field(default_factory=list)
    reason_text: Optional[str] = None
    operator_name: str = "API Operator"


class DecisionListItem(BaseModel):
    id: int
    product_id: int
    asin: str
    title: str
    current_status: str
    decision_stage: str
    decision_result: str
    reason_tags: list[str]
    reason_text: Optional[str] = None
    operator_name: str
    decided_at: datetime


class DecisionListPayload(BaseModel):
    items: list[DecisionListItem]
    pagination: Pagination


class RuleConfigPayload(BaseModel):
    id: int
    version_name: str
    min_monthly_sales: int
    min_sales_growth: Decimal
    max_rating: Decimal
    max_review_count: int
    min_price: Decimal
    min_estimated_gross_margin: Decimal
    google_trends_geo: str
    google_trends_windows: list[str]
    daily_push_limit: int
    scan_time: Optional[str] = None
    enabled_source_types: list[str]
    is_active: bool
    updated_at: datetime


class CategoryGateRulePayload(BaseModel):
    id: int
    category_name: str
    policy_level: str
    reason_tags: list[str]
    reason_text: Optional[str] = None
    can_manual_override: bool
    is_active: bool
    priority: int
    updated_at: datetime


class CategoryGateListPayload(BaseModel):
    items: list[CategoryGateRulePayload]


class CostParameterPayload(BaseModel):
    id: int
    effective_date: date
    headhaul_rmb_per_kg: Decimal
    usd_cny_rate: Decimal
    default_referral_fee_rate: Decimal
    notes: Optional[str] = None
    is_active: bool
    updated_at: datetime


class AmazonFeeScheduleItemPayload(BaseModel):
    id: int
    size_tier: str
    weight_from_kg: Optional[Decimal] = None
    weight_to_kg: Optional[Decimal] = None
    fee_usd: Decimal
    notes: Optional[str] = None


class AmazonFeeSchedulePayload(BaseModel):
    id: int
    version_name: str
    marketplace: str
    effective_date: date
    source_type: str
    source_file_path: str
    is_active: bool
    updated_at: datetime
    items: list[AmazonFeeScheduleItemPayload]


class CostParameterDetailPayload(BaseModel):
    current_cost_parameters: Optional[CostParameterPayload] = None
    active_fee_schedule: Optional[AmazonFeeSchedulePayload] = None


class PushBatchListItem(BaseModel):
    id: int
    batch_date: date
    channel: str
    candidate_count: int
    sent_count: int
    send_status: str
    snapshot_path: Optional[str] = None
    created_at: datetime


class PushBatchListPayload(BaseModel):
    items: list[PushBatchListItem]
    pagination: Pagination


class PushBatchDetailItem(BaseModel):
    id: int
    product_id: int
    asin: str
    title: str
    rank_position: int
    push_reason_summary: Optional[str] = None
    clicked_at: Optional[datetime] = None


class PushBatchDetailPayload(BaseModel):
    id: int
    batch_date: date
    channel: str
    candidate_count: int
    sent_count: int
    send_status: str
    snapshot_path: Optional[str] = None
    created_at: datetime
    items: list[PushBatchDetailItem]


class InboxItemPayload(BaseModel):
    id: int
    batch_id: int
    product_id: int
    asin: str
    title: str
    rank_position: int
    push_reason_summary: Optional[str] = None
    current_status: str
    batch_date: date
    channel: str
    clicked_at: Optional[datetime] = None
    created_at: datetime


class InboxListPayload(BaseModel):
    items: list[InboxItemPayload]
    unread_count: int


class InboxReadPayload(BaseModel):
    id: int
    clicked_at: datetime


class TaskRunListItem(BaseModel):
    id: int
    task_name: str
    task_type: str
    status: str
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    total_count: int
    success_count: int
    failed_count: int
    error_summary: Optional[str] = None
    payload: Optional[dict[str, Any]] = None
    created_at: datetime


class TaskRunListPayload(BaseModel):
    items: list[TaskRunListItem]
    pagination: Pagination


class TaskScanRunRequest(BaseModel):
    source_types: list[str] = Field(default_factory=list)
    force: bool = False


class TaskRunTriggerPayload(BaseModel):
    task_run_id: int
    status: str


class TaskRunExecutionPayload(BaseModel):
    task_run_id: int
    status: str
    total_count: int
    success_count: int
    failed_count: int
    raw_scan_records: int
    processed_products: int
    push_batch_id: Optional[int] = None
    error_summary: Optional[str] = None


class TaskRunExecutionListPayload(BaseModel):
    items: list[TaskRunExecutionPayload]


class SchedulerRunPayload(BaseModel):
    scan_date: str
    scan_time: str
    due_now: bool
    created_task_run_id: Optional[int] = None
    executed_task_run_id: Optional[int] = None
    created: bool
    executed: bool
    skipped_reason: Optional[str] = None

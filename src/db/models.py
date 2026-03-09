from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum as SqlEnum,
    ForeignKey,
    Integer,
    Index,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base
from src.db.enums import (
    DecisionResult,
    GateStatus,
    MarginConfidence,
    PolicyLevel,
    ProductStatus,
    SendStatus,
    SourceType,
    TaskStatus,
    TaskType,
    TrendDirection,
    UserRole,
    ValidationStatus,
)

ID_TYPE = BigInteger().with_variant(Integer, "sqlite")
JSON_TYPE = JSON().with_variant(JSONB, "postgresql")


def enum_type(enum_cls: type[Any]) -> SqlEnum:
    return SqlEnum(enum_cls, native_enum=False, validate_strings=True)


class CreatedAtMixin:
    created_at: Mapped[Any] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class UpdatedAtMixin(CreatedAtMixin):
    updated_at: Mapped[Any] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class User(UpdatedAtMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[UserRole] = mapped_column(enum_type(UserRole), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class RuleConfigVersion(UpdatedAtMixin, Base):
    __tablename__ = "rule_config_versions"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    version_name: Mapped[str] = mapped_column(String(100), nullable=False)
    min_monthly_sales: Mapped[int] = mapped_column(Integer, nullable=False)
    min_sales_growth: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    max_rating: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False)
    max_review_count: Mapped[int] = mapped_column(Integer, nullable=False)
    min_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    min_estimated_gross_margin: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    google_trends_geo: Mapped[str] = mapped_column(String(20), nullable=False, default="US", server_default="US")
    google_trends_windows: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    daily_push_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=20, server_default="20")
    scan_time: Mapped[Optional[str]] = mapped_column(String(20))
    enabled_source_types: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        Index("idx_rule_config_active", "is_active"),
    )


class CategoryGateRule(UpdatedAtMixin, Base):
    __tablename__ = "category_gate_rules"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    category_name: Mapped[str] = mapped_column(String(255), nullable=False)
    policy_level: Mapped[PolicyLevel] = mapped_column(enum_type(PolicyLevel), nullable=False)
    reason_tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    reason_text: Mapped[Optional[str]] = mapped_column(Text)
    can_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    created_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (
        Index("idx_category_gate_category_name", "category_name"),
        Index("idx_category_gate_active_level", "is_active", "policy_level"),
    )


class Product(UpdatedAtMixin, Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    asin: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(1000), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(255))
    brand: Mapped[Optional[str]] = mapped_column(String(255))
    price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD", server_default="USD")
    primary_keyword: Mapped[Optional[str]] = mapped_column(String(255))
    source_type: Mapped[Optional[SourceType]] = mapped_column(enum_type(SourceType))
    source_value: Mapped[Optional[str]] = mapped_column(String(255))
    first_seen_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)
    current_status: Mapped[ProductStatus] = mapped_column(
        enum_type(ProductStatus),
        nullable=False,
        default=ProductStatus.NEW,
        server_default=ProductStatus.NEW.value,
    )
    is_priority: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    raw_scan_records: Mapped[list["RawScanRecord"]] = relationship(back_populates="product")
    validations: Mapped[list["ProductValidation"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    google_trend_validations: Mapped[list["GoogleTrendValidation"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    cost_estimates: Mapped[list["ProductCostEstimate"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )
    scores: Mapped[list["ProductScore"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    decisions: Mapped[list["ProductDecision"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    push_items: Mapped[list["PushBatchItem"]] = relationship(back_populates="product")

    __table_args__ = (
        Index("idx_products_status", "current_status"),
        Index("idx_products_category", "category"),
        Index("idx_products_priority_status", "is_priority", "current_status"),
    )


class RawScanRecord(UpdatedAtMixin, Base):
    __tablename__ = "raw_scan_records"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    source_type: Mapped[SourceType] = mapped_column(enum_type(SourceType), nullable=False)
    source_value: Mapped[Optional[str]] = mapped_column(String(255))
    source_rank: Mapped[Optional[int]] = mapped_column(Integer)
    asin: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(1000), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(255))
    brand: Mapped[Optional[str]] = mapped_column(String(255))
    price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD", server_default="USD")
    scanned_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)
    gate_status: Mapped[GateStatus] = mapped_column(
        enum_type(GateStatus),
        nullable=False,
        default=GateStatus.PENDING,
        server_default=GateStatus.PENDING.value,
    )
    gate_reason_tags: Mapped[Optional[list[str]]] = mapped_column(JSON_TYPE)
    gate_rule_id: Mapped[Optional[int]] = mapped_column(ForeignKey("category_gate_rules.id", ondelete="SET NULL"))
    can_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))

    product: Mapped[Optional[Product]] = relationship(back_populates="raw_scan_records")
    gate_rule: Mapped[Optional[CategoryGateRule]] = relationship()

    __table_args__ = (
        UniqueConstraint("source_type", "source_value", "asin", "scanned_at", name="uq_raw_scan_source_asin_scanned"),
        Index("idx_raw_scan_asin_scanned_at", "asin", "scanned_at"),
        Index("idx_raw_scan_source_type_scanned_at", "source_type", "scanned_at"),
        Index("idx_raw_scan_gate_status", "gate_status"),
    )


class ProductValidation(CreatedAtMixin, Base):
    __tablename__ = "product_validations"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    validation_source: Mapped[str] = mapped_column(
        String(50), nullable=False, default="seller_sprite_web", server_default="seller_sprite_web"
    )
    monthly_sales: Mapped[Optional[int]] = mapped_column(Integer)
    sales_growth: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    search_volume: Mapped[Optional[int]] = mapped_column(Integer)
    search_trend: Mapped[Optional[TrendDirection]] = mapped_column(enum_type(TrendDirection))
    rating: Mapped[Optional[Decimal]] = mapped_column(Numeric(3, 2))
    review_count: Mapped[Optional[int]] = mapped_column(Integer)
    days_on_market: Mapped[Optional[int]] = mapped_column(Integer)
    estimated_weight_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 3))
    primary_keyword: Mapped[Optional[str]] = mapped_column(String(255))
    seller_sprite_1688_url: Mapped[Optional[str]] = mapped_column(Text)
    validation_status: Mapped[ValidationStatus] = mapped_column(enum_type(ValidationStatus), nullable=False)
    validation_error: Mapped[Optional[str]] = mapped_column(Text)
    screenshot_path: Mapped[Optional[str]] = mapped_column(Text)
    validated_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped[Product] = relationship(back_populates="validations")

    __table_args__ = (
        Index("idx_product_validations_product_time", "product_id", "validated_at"),
        Index("idx_product_validations_status", "validation_status"),
    )


class GoogleTrendValidation(CreatedAtMixin, Base):
    __tablename__ = "google_trend_validations"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    keyword: Mapped[str] = mapped_column(String(255), nullable=False)
    geo: Mapped[str] = mapped_column(String(20), nullable=False, default="US", server_default="US")
    time_range: Mapped[str] = mapped_column(String(20), nullable=False, default="90d_12m", server_default="90d_12m")
    trend_direction_90d: Mapped[Optional[TrendDirection]] = mapped_column(enum_type(TrendDirection))
    trend_direction_12m: Mapped[Optional[TrendDirection]] = mapped_column(enum_type(TrendDirection))
    seasonality_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    trend_status: Mapped[ValidationStatus] = mapped_column(enum_type(ValidationStatus), nullable=False)
    trend_conflict_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    result_link: Mapped[Optional[str]] = mapped_column(Text)
    screenshot_path: Mapped[Optional[str]] = mapped_column(Text)
    validated_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped[Product] = relationship(back_populates="google_trend_validations")

    __table_args__ = (
        Index("idx_google_trends_product_time", "product_id", "validated_at"),
        Index("idx_google_trends_keyword", "keyword"),
        Index("idx_google_trends_conflict", "trend_conflict_flag"),
    )


class CostParameterVersion(UpdatedAtMixin, Base):
    __tablename__ = "cost_parameter_versions"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    effective_date: Mapped[Any] = mapped_column(Date, nullable=False)
    headhaul_rmb_per_kg: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    usd_cny_rate: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    default_referral_fee_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    cost_estimates: Mapped[list["ProductCostEstimate"]] = relationship(back_populates="parameter_version")

    __table_args__ = (
        Index("idx_cost_params_active", "is_active"),
        Index("idx_cost_params_effective_date", "effective_date"),
    )


class AmazonFeeScheduleVersion(UpdatedAtMixin, Base):
    __tablename__ = "amazon_fee_schedule_versions"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    version_name: Mapped[str] = mapped_column(String(255), nullable=False)
    marketplace: Mapped[str] = mapped_column(String(50), nullable=False, default="US", server_default="US")
    effective_date: Mapped[Any] = mapped_column(Date, nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_file_path: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    imported_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    fee_items: Mapped[list["AmazonFeeScheduleItem"]] = relationship(
        back_populates="schedule_version", cascade="all, delete-orphan"
    )
    cost_estimates: Mapped[list["ProductCostEstimate"]] = relationship(back_populates="fee_schedule_version")

    __table_args__ = (
        Index("idx_fee_schedule_active_marketplace", "is_active", "marketplace"),
    )


class AmazonFeeScheduleItem(Base):
    __tablename__ = "amazon_fee_schedule_items"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    schedule_version_id: Mapped[int] = mapped_column(
        ForeignKey("amazon_fee_schedule_versions.id", ondelete="CASCADE"), nullable=False
    )
    size_tier: Mapped[str] = mapped_column(String(100), nullable=False)
    weight_from_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 3))
    weight_to_kg: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 3))
    fee_usd: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    schedule_version: Mapped[AmazonFeeScheduleVersion] = relationship(back_populates="fee_items")

    __table_args__ = (
        Index("idx_fee_items_schedule_tier", "schedule_version_id", "size_tier"),
    )


class ProductCostEstimate(CreatedAtMixin, Base):
    __tablename__ = "product_cost_estimates"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    parameter_version_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("cost_parameter_versions.id", ondelete="SET NULL")
    )
    fee_schedule_version_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("amazon_fee_schedule_versions.id", ondelete="SET NULL")
    )
    product_cost_usd: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    product_cost_source: Mapped[str] = mapped_column(String(50), nullable=False)
    headhaul_cost_usd: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    fba_fee_usd: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    referral_fee_usd: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2))
    estimated_gross_margin: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2))
    margin_confidence: Mapped[MarginConfidence] = mapped_column(enum_type(MarginConfidence), nullable=False)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    manual_override_reason: Mapped[Optional[str]] = mapped_column(Text)
    estimated_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped[Product] = relationship(back_populates="cost_estimates")
    parameter_version: Mapped[Optional[CostParameterVersion]] = relationship(back_populates="cost_estimates")
    fee_schedule_version: Mapped[Optional[AmazonFeeScheduleVersion]] = relationship(back_populates="cost_estimates")

    __table_args__ = (
        Index("idx_product_cost_estimates_product_time", "product_id", "estimated_at"),
        Index("idx_product_cost_estimates_manual", "is_manual_override"),
    )


class ProductScore(CreatedAtMixin, Base):
    __tablename__ = "product_scores"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    demand_score: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default="0")
    competition_score: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default="0")
    trend_score: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default="0")
    profit_score: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default="0")
    total_score: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0, server_default="0")
    grade: Mapped[str] = mapped_column(String(10), nullable=False)
    score_version: Mapped[str] = mapped_column(String(50), nullable=False)

    product: Mapped[Product] = relationship(back_populates="scores")

    __table_args__ = (
        Index("idx_product_scores_product_time", "product_id", "created_at"),
        Index("idx_product_scores_grade_total", "grade", "total_score"),
    )


class PushBatch(CreatedAtMixin, Base):
    __tablename__ = "push_batches"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    batch_date: Mapped[Any] = mapped_column(Date, nullable=False)
    channel: Mapped[str] = mapped_column(String(50), nullable=False)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    sent_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    send_status: Mapped[SendStatus] = mapped_column(enum_type(SendStatus), nullable=False)
    snapshot_path: Mapped[Optional[str]] = mapped_column(Text)

    items: Mapped[list["PushBatchItem"]] = relationship(back_populates="batch", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_push_batches_date", "batch_date"),
    )


class PushBatchItem(CreatedAtMixin, Base):
    __tablename__ = "push_batch_items"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("push_batches.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    rank_position: Mapped[int] = mapped_column(Integer, nullable=False)
    push_reason_summary: Mapped[Optional[str]] = mapped_column(Text)
    clicked_at: Mapped[Optional[Any]] = mapped_column(DateTime(timezone=True))

    batch: Mapped[PushBatch] = relationship(back_populates="items")
    product: Mapped[Product] = relationship(back_populates="push_items")

    __table_args__ = (
        Index("idx_push_items_batch_rank", "batch_id", "rank_position"),
        Index("idx_push_items_product", "product_id"),
    )


class ProductDecision(CreatedAtMixin, Base):
    __tablename__ = "product_decisions"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    decision_stage: Mapped[str] = mapped_column(String(50), nullable=False)
    decision_result: Mapped[DecisionResult] = mapped_column(enum_type(DecisionResult), nullable=False)
    reason_tags: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    reason_text: Mapped[Optional[str]] = mapped_column(Text)
    operator_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    operator_name: Mapped[str] = mapped_column(String(100), nullable=False)
    decided_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped[Product] = relationship(back_populates="decisions")

    __table_args__ = (
        Index("idx_product_decisions_product_time", "product_id", "decided_at"),
        Index("idx_product_decisions_result", "decision_result"),
    )


class TaskRun(CreatedAtMixin, Base):
    __tablename__ = "task_runs"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    task_name: Mapped[str] = mapped_column(String(100), nullable=False)
    task_type: Mapped[TaskType] = mapped_column(enum_type(TaskType), nullable=False)
    status: Mapped[TaskStatus] = mapped_column(enum_type(TaskStatus), nullable=False)
    started_at: Mapped[Optional[Any]] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[Optional[Any]] = mapped_column(DateTime(timezone=True))
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    error_summary: Mapped[Optional[str]] = mapped_column(Text)
    payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON_TYPE)

    items: Mapped[list["TaskRunItem"]] = relationship(back_populates="task_run", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_task_runs_type_created", "task_type", "created_at"),
        Index("idx_task_runs_status", "status"),
    )


class TaskRunItem(CreatedAtMixin, Base):
    __tablename__ = "task_run_items"

    id: Mapped[int] = mapped_column(ID_TYPE, primary_key=True, autoincrement=True)
    task_run_id: Mapped[int] = mapped_column(ForeignKey("task_runs.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[Optional[int]] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    raw_scan_record_id: Mapped[Optional[int]] = mapped_column(ForeignKey("raw_scan_records.id", ondelete="SET NULL"))
    status: Mapped[TaskStatus] = mapped_column(enum_type(TaskStatus), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    meta: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON_TYPE)

    task_run: Mapped[TaskRun] = relationship(back_populates="items")

    __table_args__ = (
        Index("idx_task_run_items_task_status", "task_run_id", "status"),
        Index("idx_task_run_items_product", "product_id"),
    )

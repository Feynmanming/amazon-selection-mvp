from __future__ import annotations

from datetime import date, datetime, time, timezone
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from src.db.enums import DecisionResult, GateStatus, PolicyLevel, ProductStatus, SourceType, TaskStatus, TaskType, ValidationStatus
from src.db.models import (
    AmazonFeeScheduleItem,
    AmazonFeeScheduleVersion,
    CategoryGateRule,
    CostParameterVersion,
    GoogleTrendValidation,
    Product,
    ProductCostEstimate,
    ProductDecision,
    ProductScore,
    ProductValidation,
    PushBatch,
    PushBatchItem,
    RawScanRecord,
    RuleConfigVersion,
    TaskRun,
)

REASON_TAG_LABELS = {
    "growth_too_low": "销量增速不足",
    "rating_too_high": "评分过高",
    "price_too_low": "价格过低",
    "review_count_too_high": "评论数过高",
    "gross_margin_too_low": "毛利率不足",
    "forbidden_category": "命中不做类目",
    "forbidden_category_flag": "命中不做类目",
    "manual_review_required": "需要人工复核",
    "meets_mvp_thresholds": "满足基础门槛",
    "trend_validated": "趋势校验通过",
    "margin_healthy": "利润空间健康",
    "needs_manual_review": "仍需人工观察",
    "preferred_market": "优先关注类目",
    "clear_pain_point": "痛点明确",
    "large_market": "市场规模较大",
    "fast_growth": "增速较快",
    "seasonal_but_large_market": "季节性但盘子较大",
}


def ping_database(session: Session) -> bool:
    session.execute(text("SELECT 1"))
    return True


def _latest_rows(
    session: Session,
    model: type[Any],
    product_ids: Sequence[int],
    order_column: Any,
    *,
    status_column: Optional[Any] = None,
    allowed_statuses: Optional[Sequence[str]] = None,
) -> dict[int, dict[str, Any]]:
    if not product_ids:
        return {}

    cols = [getattr(model, column.name).label(column.name) for column in model.__table__.columns]
    stmt = select(
        *cols,
        func.row_number().over(
            partition_by=model.product_id,
            order_by=order_column.desc(),
        ).label("rn"),
    ).where(model.product_id.in_(product_ids))

    if status_column is not None and allowed_statuses:
        stmt = stmt.where(status_column.in_(allowed_statuses))

    ranked = stmt.subquery()
    rows = session.execute(select(ranked).where(ranked.c.rn == 1)).mappings().all()
    return {int(row["product_id"]): dict(row) for row in rows}


def fetch_products_page(
    session: Session,
    *,
    page: int,
    page_size: int,
    status: Optional[str] = None,
    category: Optional[str] = None,
    grade: Optional[str] = None,
    is_priority: Optional[bool] = None,
    trend_conflict: Optional[bool] = None,
) -> tuple[list[dict[str, Any]], int]:
    filters = []
    if status:
        filters.append(Product.current_status == status)
    if category:
        filters.append(Product.category == category)
    if is_priority is not None:
        filters.append(Product.is_priority == is_priority)

    base_stmt = select(Product.id).where(*filters)
    total = session.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0

    latest_score = _latest_score_subquery()
    latest_trend = _latest_trend_subquery()

    id_stmt = (
        select(Product.id)
        .outerjoin(latest_score, latest_score.c.product_id == Product.id)
        .outerjoin(latest_trend, latest_trend.c.product_id == Product.id)
        .where(*filters)
    )

    if grade:
        id_stmt = id_stmt.where(latest_score.c.grade == grade)
    if trend_conflict is not None:
        id_stmt = id_stmt.where(latest_trend.c.trend_conflict_flag == trend_conflict)

    total = session.scalar(select(func.count()).select_from(id_stmt.subquery())) or 0
    paged_stmt = id_stmt.order_by(Product.is_priority.desc(), Product.last_seen_at.desc()).offset((page - 1) * page_size).limit(page_size)
    product_ids = [row[0] for row in session.execute(paged_stmt).all()]

    if not product_ids:
        return [], int(total)

    products = session.execute(select(Product).where(Product.id.in_(product_ids))).scalars().all()
    product_map = {product.id: product for product in products}

    validations = _latest_rows(
        session,
        ProductValidation,
        product_ids,
        ProductValidation.validated_at,
        status_column=ProductValidation.validation_status,
        allowed_statuses=[ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value],
    )
    trends = _latest_rows(
        session,
        GoogleTrendValidation,
        product_ids,
        GoogleTrendValidation.validated_at,
        status_column=GoogleTrendValidation.trend_status,
        allowed_statuses=[ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value],
    )
    costs = _latest_rows(session, ProductCostEstimate, product_ids, ProductCostEstimate.estimated_at)
    scores = _latest_rows(session, ProductScore, product_ids, ProductScore.created_at)
    decisions = _latest_rows(session, ProductDecision, product_ids, ProductDecision.decided_at)
    raw_scans = _latest_rows(session, RawScanRecord, product_ids, RawScanRecord.scanned_at)

    items = []
    for product_id in product_ids:
        product = product_map[product_id]
        validation = validations.get(product_id, {})
        trend = trends.get(product_id, {})
        cost = costs.get(product_id, {})
        score = scores.get(product_id, {})
        decision = decisions.get(product_id, {})
        raw_scan = raw_scans.get(product_id, {})
        items.append(
            {
                "id": product.id,
                "asin": product.asin,
                "amazon_link": f"https://www.amazon.com/dp/{product.asin}",
                "title": product.title,
                "category": product.category,
                "brand": product.brand,
                "price": product.price,
                "currency": product.currency,
                "primary_keyword": product.primary_keyword,
                "current_status": product.current_status.value,
                "is_priority": product.is_priority,
                "selection_reason": _build_selection_reason(
                    product_status=product.current_status.value,
                    decision=decision,
                    validation=validation,
                    trend=trend,
                    cost=cost,
                    score=score,
                ),
                "rejection_reason": _build_rejection_reason(
                    product_status=product.current_status.value,
                    decision=decision,
                    raw_scan=raw_scan,
                ),
                "first_seen_at": product.first_seen_at,
                "last_seen_at": product.last_seen_at,
                "monthly_sales": validation.get("monthly_sales"),
                "sales_growth": validation.get("sales_growth"),
                "search_volume": validation.get("search_volume"),
                "search_trend": _enum_value(validation.get("search_trend")),
                "google_trend_direction": _enum_value(trend.get("trend_direction_90d")) or _enum_value(trend.get("trend_direction_12m")),
                "trend_conflict_flag": trend.get("trend_conflict_flag"),
                "estimated_gross_margin": cost.get("estimated_gross_margin"),
                "margin_confidence": _enum_value(cost.get("margin_confidence")),
                "total_score": score.get("total_score"),
                "grade": score.get("grade"),
            }
        )

    return items, int(total)


def fetch_product_detail(session: Session, product_id: int) -> Optional[dict[str, Any]]:
    product = session.get(Product, product_id)
    if not product:
        return None

    validation = _latest_rows(
        session,
        ProductValidation,
        [product_id],
        ProductValidation.validated_at,
        status_column=ProductValidation.validation_status,
        allowed_statuses=[ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value],
    ).get(product_id)
    trend = _latest_rows(
        session,
        GoogleTrendValidation,
        [product_id],
        GoogleTrendValidation.validated_at,
        status_column=GoogleTrendValidation.trend_status,
        allowed_statuses=[ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value],
    ).get(product_id)
    cost = _latest_rows(session, ProductCostEstimate, [product_id], ProductCostEstimate.estimated_at).get(product_id)
    score = _latest_rows(session, ProductScore, [product_id], ProductScore.created_at).get(product_id)
    raw_scan = _latest_rows(session, RawScanRecord, [product_id], RawScanRecord.scanned_at).get(product_id)

    decision_rows = (
        session.execute(
            select(ProductDecision)
            .where(ProductDecision.product_id == product_id)
            .order_by(ProductDecision.decided_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    latest_decision = None
    if decision_rows:
        latest_decision = {
            "id": decision_rows[0].id,
            "product_id": decision_rows[0].product_id,
            "decision_stage": decision_rows[0].decision_stage,
            "decision_result": decision_rows[0].decision_result.value,
            "reason_tags": decision_rows[0].reason_tags,
            "reason_text": decision_rows[0].reason_text,
            "operator_name": decision_rows[0].operator_name,
            "decided_at": decision_rows[0].decided_at,
        }

    return {
        "id": product.id,
        "asin": product.asin,
        "amazon_link": f"https://www.amazon.com/dp/{product.asin}",
        "title": product.title,
        "category": product.category,
        "brand": product.brand,
        "price": product.price,
        "currency": product.currency,
        "primary_keyword": product.primary_keyword,
        "source_type": _enum_value(product.source_type),
        "source_value": product.source_value,
        "first_seen_at": product.first_seen_at,
        "last_seen_at": product.last_seen_at,
        "current_status": product.current_status.value,
        "is_priority": product.is_priority,
        "selection_reason": _build_selection_reason(
            product_status=product.current_status.value,
            decision=latest_decision or {},
            validation=validation or {},
            trend=trend or {},
            cost=cost or {},
            score=score or {},
        ),
        "rejection_reason": _build_rejection_reason(
            product_status=product.current_status.value,
            decision=latest_decision or {},
            raw_scan=raw_scan or {},
        ),
        "latest_validation": _normalize_mapping(validation),
        "latest_google_trend": _normalize_mapping(trend),
        "latest_cost_estimate": _normalize_mapping(cost),
        "latest_score": _normalize_mapping(score),
        "recent_decisions": [
            {
                "id": decision.id,
                "product_id": decision.product_id,
                "decision_stage": decision.decision_stage,
                "decision_result": decision.decision_result.value,
                "reason_tags": decision.reason_tags,
                "reason_text": decision.reason_text,
                "operator_name": decision.operator_name,
                "decided_at": decision.decided_at,
            }
            for decision in decision_rows
        ],
    }


def create_product_decision(
    session: Session,
    *,
    product_id: int,
    decision_stage: str,
    decision_result: DecisionResult,
    reason_tags: list[str],
    reason_text: Optional[str],
    operator_name: str,
    operator_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    product = session.get(Product, product_id)
    if not product:
        return None

    decided_at = datetime.now(timezone.utc)
    decision = ProductDecision(
        product_id=product_id,
        decision_stage=decision_stage,
        decision_result=decision_result,
        reason_tags=reason_tags,
        reason_text=reason_text,
        operator_id=operator_id,
        operator_name=operator_name,
        decided_at=decided_at,
    )
    session.add(decision)

    next_status = _product_status_from_decision(decision_result)
    product.current_status = next_status
    product.is_priority = next_status in {ProductStatus.NEXT_ROUND, ProductStatus.RECOMMENDED}
    session.flush()

    return {
        "id": decision.id,
        "product_id": product.id,
        "asin": product.asin,
        "title": product.title,
        "current_status": product.current_status.value,
        "decision_stage": decision.decision_stage,
        "decision_result": decision.decision_result.value,
        "reason_tags": decision.reason_tags,
        "reason_text": decision.reason_text,
        "operator_name": decision.operator_name,
        "decided_at": decision.decided_at,
    }


def fetch_decisions_page(
    session: Session,
    *,
    page: int,
    page_size: int,
    decision_result: Optional[str] = None,
    operator_name: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> tuple[list[dict[str, Any]], int]:
    stmt = select(ProductDecision, Product.asin, Product.title, Product.current_status).join(
        Product, Product.id == ProductDecision.product_id
    )

    if decision_result:
        stmt = stmt.where(ProductDecision.decision_result == decision_result)
    if operator_name:
        stmt = stmt.where(ProductDecision.operator_name.ilike(f"%{operator_name}%"))
    if date_from:
        stmt = stmt.where(ProductDecision.decided_at >= _date_start(date_from))
    if date_to:
        stmt = stmt.where(ProductDecision.decided_at <= _date_end(date_to))

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.execute(
        stmt.order_by(ProductDecision.decided_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = []
    for decision, asin, title, current_status in rows:
        items.append(
            {
                "id": decision.id,
                "product_id": decision.product_id,
                "asin": asin,
                "title": title,
                "current_status": current_status.value,
                "decision_stage": decision.decision_stage,
                "decision_result": decision.decision_result.value,
                "reason_tags": decision.reason_tags,
                "reason_text": decision.reason_text,
                "operator_name": decision.operator_name,
                "decided_at": decision.decided_at,
            }
        )
    return items, int(total)


def fetch_active_rule_config(session: Session) -> Optional[dict[str, Any]]:
    rule = session.scalar(
        select(RuleConfigVersion)
        .where(RuleConfigVersion.is_active.is_(True))
        .order_by(RuleConfigVersion.updated_at.desc())
        .limit(1)
    )
    if not rule:
        return None

    return {
        "id": rule.id,
        "version_name": rule.version_name,
        "min_monthly_sales": rule.min_monthly_sales,
        "min_sales_growth": rule.min_sales_growth,
        "max_rating": rule.max_rating,
        "max_review_count": rule.max_review_count,
        "min_price": rule.min_price,
        "min_estimated_gross_margin": rule.min_estimated_gross_margin,
        "google_trends_geo": rule.google_trends_geo,
        "google_trends_windows": rule.google_trends_windows,
        "daily_push_limit": rule.daily_push_limit,
        "scan_time": rule.scan_time,
        "enabled_source_types": rule.enabled_source_types,
        "is_active": rule.is_active,
        "updated_at": rule.updated_at,
    }


def fetch_category_gate_rules(session: Session) -> list[dict[str, Any]]:
    rules = session.execute(
        select(CategoryGateRule)
        .where(CategoryGateRule.is_active.is_(True))
        .order_by(CategoryGateRule.priority.asc(), CategoryGateRule.category_name.asc())
    ).scalars().all()
    return [
        {
            "id": rule.id,
            "category_name": rule.category_name,
            "policy_level": rule.policy_level.value,
            "reason_tags": rule.reason_tags,
            "reason_text": rule.reason_text,
            "can_manual_override": rule.can_manual_override,
            "is_active": rule.is_active,
            "priority": rule.priority,
            "updated_at": rule.updated_at,
        }
        for rule in rules
    ]


def fetch_active_cost_parameters(session: Session) -> dict[str, Any]:
    params = session.scalar(
        select(CostParameterVersion)
        .where(CostParameterVersion.is_active.is_(True))
        .order_by(CostParameterVersion.effective_date.desc())
        .limit(1)
    )
    schedule = session.scalar(
        select(AmazonFeeScheduleVersion)
        .where(AmazonFeeScheduleVersion.is_active.is_(True))
        .order_by(AmazonFeeScheduleVersion.effective_date.desc())
        .limit(1)
    )

    schedule_items = []
    if schedule:
        fee_items = session.execute(
            select(AmazonFeeScheduleItem)
            .where(AmazonFeeScheduleItem.schedule_version_id == schedule.id)
            .order_by(AmazonFeeScheduleItem.size_tier.asc())
        ).scalars().all()
        schedule_items = [
            {
                "id": item.id,
                "size_tier": item.size_tier,
                "weight_from_kg": item.weight_from_kg,
                "weight_to_kg": item.weight_to_kg,
                "fee_usd": item.fee_usd,
                "notes": item.notes,
            }
            for item in fee_items
        ]

    return {
        "current_cost_parameters": (
            {
                "id": params.id,
                "effective_date": params.effective_date,
                "headhaul_rmb_per_kg": params.headhaul_rmb_per_kg,
                "usd_cny_rate": params.usd_cny_rate,
                "default_referral_fee_rate": params.default_referral_fee_rate,
                "notes": params.notes,
                "is_active": params.is_active,
                "updated_at": params.updated_at,
            }
            if params
            else None
        ),
        "active_fee_schedule": (
            {
                "id": schedule.id,
                "version_name": schedule.version_name,
                "marketplace": schedule.marketplace,
                "effective_date": schedule.effective_date,
                "source_type": schedule.source_type,
                "source_file_path": schedule.source_file_path,
                "is_active": schedule.is_active,
                "updated_at": schedule.updated_at,
                "items": schedule_items,
            }
            if schedule
            else None
        ),
    }


def fetch_push_batches_page(
    session: Session,
    *,
    page: int,
    page_size: int,
    batch_date: Optional[date] = None,
    channel: Optional[str] = None,
) -> tuple[list[dict[str, Any]], int]:
    stmt = select(PushBatch)
    if batch_date:
        stmt = stmt.where(PushBatch.batch_date == batch_date)
    if channel:
        stmt = stmt.where(PushBatch.channel == channel)

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    batches = session.execute(
        stmt.order_by(PushBatch.batch_date.desc(), PushBatch.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()

    return (
        [
            {
                "id": batch.id,
                "batch_date": batch.batch_date,
                "channel": batch.channel,
                "candidate_count": batch.candidate_count,
                "sent_count": batch.sent_count,
                "send_status": batch.send_status.value,
                "snapshot_path": batch.snapshot_path,
                "created_at": batch.created_at,
            }
            for batch in batches
        ],
        int(total),
    )


def fetch_push_batch_detail(session: Session, batch_id: int) -> Optional[dict[str, Any]]:
    batch = session.get(PushBatch, batch_id)
    if not batch:
        return None

    rows = session.execute(
        select(PushBatchItem, Product.asin, Product.title)
        .join(Product, Product.id == PushBatchItem.product_id)
        .where(PushBatchItem.batch_id == batch_id)
        .order_by(PushBatchItem.rank_position.asc())
    ).all()
    items = [
        {
            "id": item.id,
            "product_id": item.product_id,
            "asin": asin,
            "title": title,
            "rank_position": item.rank_position,
            "push_reason_summary": item.push_reason_summary,
            "clicked_at": item.clicked_at,
        }
        for item, asin, title in rows
    ]

    return {
        "id": batch.id,
        "batch_date": batch.batch_date,
        "channel": batch.channel,
        "candidate_count": batch.candidate_count,
        "sent_count": batch.sent_count,
        "send_status": batch.send_status.value,
        "snapshot_path": batch.snapshot_path,
        "created_at": batch.created_at,
        "items": items,
    }


def fetch_system_inbox(
    session: Session,
    *,
    unread_only: bool = False,
    limit: int = 20,
) -> dict[str, Any]:
    base_stmt = (
        select(
            PushBatchItem,
            Product.asin,
            Product.title,
            Product.current_status,
            PushBatch.batch_date,
            PushBatch.channel,
        )
        .join(Product, Product.id == PushBatchItem.product_id)
        .join(PushBatch, PushBatch.id == PushBatchItem.batch_id)
        .where(PushBatch.channel == "system_inbox")
    )

    unread_count = int(
        session.scalar(
            select(func.count())
            .select_from(PushBatchItem)
            .join(PushBatch, PushBatch.id == PushBatchItem.batch_id)
            .where(PushBatch.channel == "system_inbox", PushBatchItem.clicked_at.is_(None))
        )
        or 0
    )

    if unread_only:
        base_stmt = base_stmt.where(PushBatchItem.clicked_at.is_(None))

    rows = session.execute(
        base_stmt.order_by(PushBatchItem.created_at.desc(), PushBatchItem.rank_position.asc()).limit(limit)
    ).all()
    items = [
        {
            "id": item.id,
            "batch_id": item.batch_id,
            "product_id": item.product_id,
            "asin": asin,
            "title": title,
            "rank_position": item.rank_position,
            "push_reason_summary": item.push_reason_summary,
            "current_status": current_status.value,
            "batch_date": batch_date,
            "channel": channel,
            "clicked_at": item.clicked_at,
            "created_at": item.created_at,
        }
        for item, asin, title, current_status, batch_date, channel in rows
    ]
    return {"items": items, "unread_count": unread_count}


def mark_push_item_read(session: Session, item_id: int) -> Optional[dict[str, Any]]:
    item = session.get(PushBatchItem, item_id)
    if not item:
        return None
    if item.clicked_at is None:
        item.clicked_at = datetime.now(timezone.utc)
    session.flush()
    return {"id": item.id, "clicked_at": item.clicked_at}


def fetch_dashboard_overview(session: Session) -> dict[str, int]:
    today = datetime.now(timezone.utc).date()
    today_start = _date_start(today)
    today_end = _date_end(today)

    latest_trend = _latest_trend_subquery()
    pending_statuses = [
        ProductStatus.MANUAL_REVIEW.value,
        ProductStatus.WATCHLIST.value,
        ProductStatus.NEXT_ROUND.value,
    ]

    return {
        "today_scanned": int(
            session.scalar(
                select(func.count())
                .select_from(RawScanRecord)
                .where(RawScanRecord.scanned_at >= today_start, RawScanRecord.scanned_at <= today_end)
            )
            or 0
        ),
        "today_blocked": int(
            session.scalar(
                select(func.count())
                .select_from(RawScanRecord)
                .where(
                    RawScanRecord.scanned_at >= today_start,
                    RawScanRecord.scanned_at <= today_end,
                    RawScanRecord.gate_status == GateStatus.BLOCKED,
                )
            )
            or 0
        ),
        "today_validated": int(
            session.scalar(
                select(func.count())
                .select_from(ProductValidation)
                .where(
                    ProductValidation.validated_at >= today_start,
                    ProductValidation.validated_at <= today_end,
                    ProductValidation.validation_status.in_(
                        [ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value]
                    ),
                )
            )
            or 0
        ),
        "today_trend_checked": int(
            session.scalar(
                select(func.count())
                .select_from(GoogleTrendValidation)
                .where(
                    GoogleTrendValidation.validated_at >= today_start,
                    GoogleTrendValidation.validated_at <= today_end,
                    GoogleTrendValidation.trend_status.in_(
                        [ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value]
                    ),
                )
            )
            or 0
        ),
        "today_pushed": int(
            session.scalar(
                select(func.coalesce(func.sum(PushBatch.sent_count), 0))
                .where(PushBatch.batch_date == today, PushBatch.channel == "system_inbox")
            )
            or 0
        ),
        "unread_push_items": int(
            session.scalar(
                select(func.count())
                .select_from(PushBatchItem)
                .join(PushBatch, PushBatch.id == PushBatchItem.batch_id)
                .where(PushBatch.channel == "system_inbox", PushBatchItem.clicked_at.is_(None))
            )
            or 0
        ),
        "trend_conflicts": int(
            session.scalar(
                select(func.count())
                .select_from(latest_trend)
                .where(latest_trend.c.trend_conflict_flag.is_(True))
            )
            or 0
        ),
        "pending_manual_reviews": int(
            session.scalar(
                select(func.count())
                .select_from(Product)
                .where(Product.current_status.in_(pending_statuses))
            )
            or 0
        ),
    }


def fetch_task_runs_page(
    session: Session,
    *,
    page: int,
    page_size: int,
    task_type: Optional[str] = None,
    status: Optional[str] = None,
) -> tuple[list[dict[str, Any]], int]:
    stmt = select(TaskRun)
    if task_type:
        stmt = stmt.where(TaskRun.task_type == task_type)
    if status:
        stmt = stmt.where(TaskRun.status == status)

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.execute(
        stmt.order_by(TaskRun.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()

    items = [
        _flatten_task_run_payload(
            {
            "id": row.id,
            "task_name": row.task_name,
            "task_type": row.task_type.value,
            "status": row.status.value,
            "started_at": row.started_at,
            "finished_at": row.finished_at,
            "total_count": row.total_count,
            "success_count": row.success_count,
            "failed_count": row.failed_count,
            "error_summary": row.error_summary,
            "payload": row.payload,
            "created_at": row.created_at,
        }
        )
        for row in rows
    ]
    return items, int(total)


def save_category_gate_rule(
    session: Session,
    *,
    category_name: str,
    policy_level: str,
    reason_tags: list[str],
    reason_text: Optional[str],
    can_manual_override: bool,
    is_active: bool,
    priority: int,
    updated_by: Optional[int],
    rule_id: Optional[int] = None,
) -> dict[str, Any]:
    if rule_id is not None:
        rule = session.get(CategoryGateRule, rule_id)
        if rule is None:
            raise ValueError("category gate rule not found")
    else:
        rule = CategoryGateRule(created_by=updated_by)
        session.add(rule)

    rule.category_name = category_name.strip()
    rule.policy_level = PolicyLevel(policy_level)
    rule.reason_tags = reason_tags
    rule.reason_text = reason_text.strip() if reason_text else None
    rule.can_manual_override = can_manual_override
    rule.is_active = is_active
    rule.priority = priority
    rule.updated_by = updated_by
    session.flush()
    return {
        "id": rule.id,
        "category_name": rule.category_name,
        "policy_level": rule.policy_level.value,
        "reason_tags": rule.reason_tags,
        "reason_text": rule.reason_text,
        "can_manual_override": rule.can_manual_override,
        "is_active": rule.is_active,
        "priority": rule.priority,
        "updated_at": rule.updated_at,
    }


def create_scan_task_run(
    session: Session,
    *,
    source_types: list[str],
    force: bool,
    task_name: str = "manual_scan_run",
    trigger: str = "api",
    payload_extra: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    payload = {"source_types": source_types, "force": force, "trigger": trigger}
    if payload_extra:
        payload.update(payload_extra)
    task = TaskRun(
        task_name=task_name,
        task_type=TaskType.SCAN,
        status=TaskStatus.PENDING,
        started_at=None,
        finished_at=None,
        total_count=0,
        success_count=0,
        failed_count=0,
        error_summary=None,
        payload=payload,
    )
    session.add(task)
    session.flush()
    return {"task_run_id": task.id, "status": task.status.value}


def retry_task_run(session: Session, task_run_id: int) -> Optional[dict[str, Any]]:
    task = session.get(TaskRun, task_run_id)
    if not task:
        return None

    retry_task = TaskRun(
        task_name=f"{task.task_name}_retry",
        task_type=task.task_type,
        status=TaskStatus.PENDING,
        started_at=None,
        finished_at=None,
        total_count=0,
        success_count=0,
        failed_count=0,
        error_summary=None,
        payload={
            "retry_of_task_run_id": task.id,
            "original_payload": task.payload,
            "trigger": "api_retry",
        },
    )
    session.add(retry_task)
    session.flush()
    return {"task_run_id": retry_task.id, "status": retry_task.status.value}


def _latest_score_subquery():
    ranked = (
        select(
            ProductScore.product_id.label("product_id"),
            ProductScore.grade.label("grade"),
            ProductScore.total_score.label("total_score"),
            func.row_number()
            .over(partition_by=ProductScore.product_id, order_by=ProductScore.created_at.desc())
            .label("rn"),
        )
    ).subquery()
    return select(ranked).where(ranked.c.rn == 1).subquery()


def _latest_trend_subquery():
    ranked = (
        select(
            GoogleTrendValidation.product_id.label("product_id"),
            GoogleTrendValidation.trend_direction_90d.label("trend_direction_90d"),
            GoogleTrendValidation.trend_direction_12m.label("trend_direction_12m"),
            GoogleTrendValidation.trend_conflict_flag.label("trend_conflict_flag"),
            func.row_number()
            .over(
                partition_by=GoogleTrendValidation.product_id,
                order_by=GoogleTrendValidation.validated_at.desc(),
            )
            .label("rn"),
        )
        .where(
            GoogleTrendValidation.trend_status.in_(
                [ValidationStatus.SUCCESS.value, ValidationStatus.MANUAL_OVERRIDE.value]
            )
        )
    ).subquery()
    return select(ranked).where(ranked.c.rn == 1).subquery()


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def _flatten_task_run_payload(item: dict[str, Any]) -> dict[str, Any]:
    payload = item.get("payload") or {}
    breakdown = payload.get("source_breakdown") or {}
    if isinstance(breakdown, dict):
        for source_type, count in breakdown.items():
            item[f"source_count__{source_type}"] = count
    return item


def _build_selection_reason(
    *,
    product_status: str,
    decision: dict[str, Any],
    validation: dict[str, Any],
    trend: dict[str, Any],
    cost: dict[str, Any],
    score: dict[str, Any],
) -> str:
    decision_result = _enum_value(decision.get("decision_result"))
    if decision_result in {DecisionResult.WATCH.value, DecisionResult.NEXT_ROUND.value, DecisionResult.RECOMMEND.value}:
        return decision.get("reason_text") or _join_reason_tags(decision.get("reason_tags"))
    if product_status == ProductStatus.REJECTED.value:
        return "-"

    reasons: list[str] = []
    if score.get("grade") in {"S", "A"}:
        reasons.append(f"{score.get('grade')}级候选")
    if validation.get("sales_growth") is not None and validation.get("sales_growth") >= Decimal("0.10"):
        reasons.append("销量增速达标")
    if cost.get("estimated_gross_margin") is not None and cost.get("estimated_gross_margin") >= Decimal("25.00"):
        reasons.append("毛利率达标")
    trend_direction = _enum_value(trend.get("trend_direction_90d")) or _enum_value(trend.get("trend_direction_12m"))
    if trend_direction == "up":
        reasons.append("趋势向上")
    if not reasons:
        reasons.append("等待进一步人工判断")
    return "；".join(reasons)


def _build_rejection_reason(
    *,
    product_status: str,
    decision: dict[str, Any],
    raw_scan: dict[str, Any],
) -> str:
    decision_result = _enum_value(decision.get("decision_result"))
    if decision_result == DecisionResult.REJECT.value:
        return decision.get("reason_text") or _join_reason_tags(decision.get("reason_tags"))
    if product_status == ProductStatus.REJECTED.value:
        return _join_reason_tags(raw_scan.get("gate_reason_tags")) or "未满足当前筛选门槛"
    return "-"


def _join_reason_tags(tags: Any) -> str:
    if not tags:
        return ""
    if not isinstance(tags, list):
        return str(tags)
    parts = [REASON_TAG_LABELS.get(str(tag), str(tag)) for tag in tags if str(tag).strip()]
    return "；".join(parts)


def _normalize_mapping(mapping: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not mapping:
        return None
    return {key: _enum_value(value) for key, value in mapping.items() if key != "rn"}


def _product_status_from_decision(decision_result: DecisionResult) -> ProductStatus:
    mapping = {
        DecisionResult.REJECT: ProductStatus.REJECTED,
        DecisionResult.WATCH: ProductStatus.WATCHLIST,
        DecisionResult.NEXT_ROUND: ProductStatus.NEXT_ROUND,
        DecisionResult.RECOMMEND: ProductStatus.RECOMMENDED,
    }
    return mapping[decision_result]


def _date_start(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _date_end(value: date) -> datetime:
    return datetime.combine(value, time.max, tzinfo=timezone.utc)

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.enums import (
    GateStatus,
    ProductStatus,
    SourceType,
    SendStatus,
    TaskStatus,
    TaskType,
)
from src.db.models import (
    CategoryGateRule,
    GoogleTrendValidation,
    Product,
    ProductCostEstimate,
    ProductDecision,
    ProductScore,
    ProductValidation,
    PushBatch,
    PushBatchItem,
    RawScanRecord,
    TaskRun,
    TaskRunItem,
)
from src.integrations import build_prepared_row_provider, get_integration_settings
from src.integrations.google_trends import GoogleTrendSnapshot, GoogleTrendsClient

from src.db.seed import (
    DEFAULT_SHEET,
    DEFAULT_WORKBOOK,
    PreparedRow,
    apply_runtime_category_gate,
    build_raw_scan_record,
    compute_trend_score,
    determine_decision,
    detect_trend_conflict,
    ensure_category_rules,
    ensure_cost_parameters,
    ensure_fee_schedule,
    ensure_rule_config,
    ensure_users,
    passes_mvp_rules,
    push_reason_summary,
    quantize,
    score_to_grade,
)

AUTO_QUEUE_STATUSES = {
    ProductStatus.NEW,
    ProductStatus.VERIFYING,
    ProductStatus.VERIFIED,
    ProductStatus.RANKED,
    ProductStatus.PUSHED,
    ProductStatus.MANUAL_REVIEW,
    ProductStatus.REJECTED,
}
PUSHABLE_STATUSES = {
    ProductStatus.MANUAL_REVIEW,
    ProductStatus.WATCHLIST,
    ProductStatus.NEXT_ROUND,
    ProductStatus.RECOMMENDED,
}


@dataclass
class TaskExecutionSummary:
    task_run_id: int
    status: str
    total_count: int
    success_count: int
    failed_count: int
    raw_scan_records: int
    processed_products: int
    push_batch_id: Optional[int]
    error_summary: Optional[str]
    source_breakdown: Optional[dict[str, int]] = None


def execute_pending_task_runs(
    session_factory,
    *,
    limit: int = 1,
    workbook_path: Path = DEFAULT_WORKBOOK,
    sheet_name: str = DEFAULT_SHEET,
) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for _ in range(limit):
        with session_factory() as session:
            task = session.scalar(
                select(TaskRun)
                .where(TaskRun.task_type == TaskType.SCAN, TaskRun.status == TaskStatus.PENDING)
                .order_by(TaskRun.created_at.asc())
                .limit(1)
            )
            if not task:
                break
            task_id = task.id

        with session_factory() as session:
            result = execute_task_run(
                session,
                task_id,
                workbook_path=workbook_path,
                sheet_name=sheet_name,
            )
            results.append(result)
    return results


def execute_task_run(
    session: Session,
    task_run_id: int,
    *,
    workbook_path: Path = DEFAULT_WORKBOOK,
    sheet_name: str = DEFAULT_SHEET,
) -> dict[str, object]:
    task = session.get(TaskRun, task_run_id)
    if task is None:
        raise ValueError("task run not found")
    if task.task_type != TaskType.SCAN:
        raise ValueError("only scan task execution is implemented in MVP")
    if task.status not in {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.FAILED}:
        raise ValueError(f"task status {task.status.value} cannot be executed")

    started_at = datetime.now(timezone.utc)
    task.status = TaskStatus.RUNNING
    task.started_at = started_at
    task.finished_at = None
    task.error_summary = None
    task.total_count = 0
    task.success_count = 0
    task.failed_count = 0
    session.flush()

    try:
        summary = _execute_scan_task(
            session,
            task,
            workbook_path=workbook_path,
            sheet_name=sheet_name,
        )
        task.status = TaskStatus(summary.status)
        task.total_count = summary.total_count
        task.success_count = summary.success_count
        task.failed_count = summary.failed_count
        task.error_summary = summary.error_summary
        task.finished_at = datetime.now(timezone.utc)

        integration_settings = get_integration_settings()
        payload = dict(task.payload or {})
        payload.update(
            {
                "executor": "prepared_row_provider",
                "pipeline_mode": integration_settings.scan_pipeline_mode,
                "amazon_scan_mode": integration_settings.amazon_scan_mode,
                "seller_sprite_scan_mode": integration_settings.seller_sprite_scan_mode,
                "seller_sprite_validation_mode": integration_settings.seller_sprite_validation_mode,
                "workbook_name": str(workbook_path.name),
                "sheet_name": sheet_name,
                "raw_scan_records": summary.raw_scan_records,
                "processed_products": summary.processed_products,
                "push_batch_id": summary.push_batch_id,
                "source_breakdown": summary.source_breakdown or {},
                "last_execution_status": summary.status,
            }
        )
        task.payload = payload
        session.commit()
        return summary.__dict__
    except Exception as exc:
        session.rollback()
        failed_task = session.get(TaskRun, task_run_id)
        if failed_task is not None:
            failed_task.status = TaskStatus.FAILED
            failed_task.finished_at = datetime.now(timezone.utc)
            failed_task.error_summary = str(exc)[:500]
            session.commit()
        raise


def _execute_scan_task(
    session: Session,
    task: TaskRun,
    *,
    workbook_path: Path,
    sheet_name: str,
) -> TaskExecutionSummary:
    admin_user = ensure_users(session)
    rule_config = ensure_rule_config(session, admin_user.id)
    category_rules = ensure_category_rules(session, admin_user.id)
    cost_parameters = ensure_cost_parameters(session, admin_user.id)
    fee_schedule = ensure_fee_schedule(session, admin_user.id)
    session.flush()

    payload = _task_scan_payload(task)
    source_types = payload.get("source_types") or []
    force = bool(payload.get("force", False))
    integration_settings = get_integration_settings()
    if workbook_path != DEFAULT_WORKBOOK or sheet_name != DEFAULT_SHEET:
        integration_settings = integration_settings.__class__(
            **{
                **integration_settings.__dict__,
                "sample_workbook_path": workbook_path,
                "sample_sheet_name": sheet_name,
            }
        )
    provider = build_prepared_row_provider(integration_settings)
    prepared_rows = provider.load_prepared_rows(source_types)
    category_rule_rows = session.execute(
        select(CategoryGateRule)
        .where(CategoryGateRule.is_active.is_(True))
        .order_by(CategoryGateRule.priority.asc(), CategoryGateRule.category_name.asc())
    ).scalars().all()
    for prepared in prepared_rows:
        apply_runtime_category_gate(prepared, category_rule_rows)
    source_breakdown = _build_source_breakdown(prepared_rows, source_types=source_types)

    task.total_count = len(prepared_rows)
    if not prepared_rows:
        return TaskExecutionSummary(
            task_run_id=task.id,
            status=TaskStatus.SUCCESS.value,
            total_count=0,
            success_count=0,
            failed_count=0,
            raw_scan_records=0,
            processed_products=0,
            push_batch_id=None,
            error_summary=None,
            source_breakdown=source_breakdown,
        )

    run_time = datetime.now(timezone.utc)
    prepared_by_asin = _pick_primary_rows(prepared_rows)
    existing_products = {
        product.asin: product
        for product in session.execute(
            select(Product).where(Product.asin.in_(list(prepared_by_asin.keys())))
        ).scalars().all()
    }

    product_by_asin: dict[str, Product] = {}
    processed_pairs: list[tuple[PreparedRow, Product]] = []

    for prepared in prepared_by_asin.values():
        if prepared.gate_status == GateStatus.BLOCKED and not prepared.can_manual_override:
            continue

        product = existing_products.get(prepared.asin)
        if product is None:
            product = Product(
                asin=prepared.asin,
                title=prepared.title,
                category=prepared.category,
                brand=prepared.brand,
                price=prepared.price,
                currency="USD",
                primary_keyword=prepared.primary_keyword,
                source_type=prepared.source_type,
                source_value=prepared.source_value,
                first_seen_at=run_time,
                last_seen_at=run_time,
                current_status=_auto_product_status(prepared),
                is_priority=_should_prioritize(prepared),
            )
            session.add(product)
            session.flush()
            existing_products[prepared.asin] = product
        else:
            _refresh_product(product, prepared, run_time=run_time, force=force, session=session)

        product_by_asin[prepared.asin] = product
        processed_pairs.append((prepared, product))

    trend_snapshots = _collect_google_trend_snapshots(processed_pairs, integration_settings)

    validation_rows = [
        _build_validation(prepared, product.id, run_time=run_time)
        for prepared, product in processed_pairs
    ]
    trend_rows = [
        _build_trend_validation(
            prepared,
            product.id,
            run_time=run_time,
            snapshot=trend_snapshots.get(prepared.asin),
        )
        for prepared, product in processed_pairs
    ]
    cost_rows = [
        _build_cost_estimate(
            prepared,
            product.id,
            parameter_version_id=cost_parameters.id,
            fee_schedule_version_id=fee_schedule.id,
            run_time=run_time,
        )
        for prepared, product in processed_pairs
    ]
    score_rows = [
        _build_score(prepared, product.id, score_version=rule_config.version_name)
        for prepared, product in processed_pairs
    ]
    session.add_all(validation_rows)
    session.add_all(trend_rows)
    session.add_all(cost_rows)
    session.add_all(score_rows)
    session.flush()

    raw_scan_contexts: list[tuple[PreparedRow, RawScanRecord, Optional[Product]]] = []
    for prepared in prepared_rows:
        gate_rule_id = category_rules.get(prepared.gate_rule_name)
        product = product_by_asin.get(prepared.asin)
        raw_scan = build_raw_scan_record(
            prepared,
            gate_rule_id=gate_rule_id,
            product_id=product.id if product else None,
        )
        raw_scan.scanned_at = run_time
        session.add(raw_scan)
        raw_scan_contexts.append((prepared, raw_scan, product))
    session.flush()

    task_items: list[TaskRunItem] = []
    for prepared, raw_scan, product in raw_scan_contexts:
        task_items.append(
            TaskRunItem(
                task_run_id=task.id,
                product_id=product.id if product else None,
                raw_scan_record_id=raw_scan.id,
                status=TaskStatus.SUCCESS,
                error_message=None,
                meta={
                    "asin": prepared.asin,
                    "source_type": prepared.source_type.value,
                    "gate_status": prepared.gate_status.value,
                    "grade": prepared.grade,
                    "auto_status": product.current_status.value if product else "blocked",
                },
            )
        )
    session.add_all(task_items)
    session.flush()

    push_batch = _build_push_batch(
        processed_pairs,
        batch_date=run_time.date(),
        daily_push_limit=rule_config.daily_push_limit,
    )
    if push_batch is not None:
        session.add(push_batch)
        session.flush()

    return TaskExecutionSummary(
        task_run_id=task.id,
        status=TaskStatus.SUCCESS.value,
        total_count=len(prepared_rows),
        success_count=len(task_items),
        failed_count=0,
        raw_scan_records=len(raw_scan_contexts),
        processed_products=len(processed_pairs),
        push_batch_id=push_batch.id if push_batch else None,
        error_summary=None,
        source_breakdown=source_breakdown,
    )


def _pick_primary_rows(prepared_rows: list[PreparedRow]) -> dict[str, PreparedRow]:
    best_by_asin: dict[str, PreparedRow] = {}
    for prepared in prepared_rows:
        current = best_by_asin.get(prepared.asin)
        if current is None:
            best_by_asin[prepared.asin] = prepared
            continue
        if (prepared.total_score, prepared.source_rank * -1) > (current.total_score, current.source_rank * -1):
            best_by_asin[prepared.asin] = prepared
    return best_by_asin


def _build_source_breakdown(prepared_rows: list[PreparedRow], *, source_types: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {source_type: 0 for source_type in source_types}
    for prepared in prepared_rows:
        key = prepared.source_type.value
        counts[key] = counts.get(key, 0) + 1
    return counts


def _auto_product_status(prepared: PreparedRow) -> ProductStatus:
    if prepared.current_status in {ProductStatus.WATCHLIST, ProductStatus.NEXT_ROUND, ProductStatus.RECOMMENDED}:
        return ProductStatus.MANUAL_REVIEW
    return ProductStatus.REJECTED


def _should_prioritize(prepared: PreparedRow) -> bool:
    return prepared.current_status in {ProductStatus.NEXT_ROUND, ProductStatus.RECOMMENDED}


def _refresh_product(
    product: Product,
    prepared: PreparedRow,
    *,
    run_time: datetime,
    force: bool,
    session: Session,
) -> None:
    product.title = prepared.title or product.title
    product.category = prepared.category or product.category
    product.brand = prepared.brand or product.brand
    product.price = prepared.price if prepared.price is not None else product.price
    product.primary_keyword = prepared.primary_keyword or product.primary_keyword
    product.source_type = prepared.source_type
    product.source_value = prepared.source_value
    product.last_seen_at = run_time

    if product.current_status in AUTO_QUEUE_STATUSES or force:
        if _has_manual_override_decision(session, product.id):
            return
        product.current_status = _auto_product_status(prepared)
        product.is_priority = _should_prioritize(prepared)
    else:
        product.is_priority = product.is_priority or _should_prioritize(prepared)


def _has_manual_override_decision(session: Session, product_id: int) -> bool:
    decision = session.scalar(
        select(ProductDecision)
        .where(ProductDecision.product_id == product_id)
        .order_by(ProductDecision.decided_at.desc())
        .limit(1)
    )
    if decision is None:
        return False
    return decision.operator_name not in {"Seed Operator", "System Auto Scan"}


def _build_validation(prepared: PreparedRow, product_id: int, *, run_time: datetime) -> ProductValidation:
    return ProductValidation(
        product_id=product_id,
        validation_source="seller_sprite_web_sample_executor",
        monthly_sales=prepared.monthly_sales,
        sales_growth=prepared.sales_growth,
        search_volume=prepared.search_volume,
        search_trend=prepared.search_trend,
        rating=prepared.rating,
        review_count=prepared.review_count,
        days_on_market=prepared.days_on_market,
        estimated_weight_kg=prepared.estimated_weight_kg,
        primary_keyword=prepared.primary_keyword,
        seller_sprite_1688_url=None,
        validation_status=prepared.validation_status,
        validation_error=None,
        screenshot_path=None,
        validated_at=run_time + timedelta(minutes=5),
    )


def _build_trend_validation(
    prepared: PreparedRow,
    product_id: int,
    *,
    run_time: datetime,
    snapshot: Optional[GoogleTrendSnapshot],
) -> GoogleTrendValidation:
    keyword = prepared.primary_keyword or prepared.category or prepared.asin
    if snapshot is None:
        snapshot = GoogleTrendSnapshot(
            keyword=keyword,
            geo="US",
            trend_direction_90d=prepared.google_trend_direction_90d,
            trend_direction_12m=prepared.google_trend_direction_12m,
            seasonality_flag=prepared.seasonality_flag,
            trend_status=prepared.validation_status,
            trend_conflict_flag=prepared.trend_conflict_flag,
            result_link=f"https://trends.google.com/trends/explore?geo=US&q={quote_plus(keyword)}",
            screenshot_path=None,
            error_message=None,
        )
    return GoogleTrendValidation(
        product_id=product_id,
        keyword=snapshot.keyword,
        geo=snapshot.geo,
        time_range="90d_12m",
        trend_direction_90d=snapshot.trend_direction_90d,
        trend_direction_12m=snapshot.trend_direction_12m,
        seasonality_flag=snapshot.seasonality_flag,
        trend_status=snapshot.trend_status,
        trend_conflict_flag=snapshot.trend_conflict_flag,
        result_link=snapshot.result_link,
        screenshot_path=snapshot.screenshot_path,
        validated_at=run_time + timedelta(minutes=10),
    )


def _collect_google_trend_snapshots(
    processed_pairs: list[tuple[PreparedRow, Product]],
    integration_settings,
) -> dict[str, GoogleTrendSnapshot]:
    snapshots: dict[str, GoogleTrendSnapshot] = {}
    if not processed_pairs:
        return snapshots

    if integration_settings.google_trends_mode == "sample":
        for prepared, _ in processed_pairs:
            keyword = prepared.primary_keyword or prepared.category or prepared.asin
            snapshots[prepared.asin] = GoogleTrendSnapshot(
                keyword=keyword,
                geo="US",
                trend_direction_90d=prepared.google_trend_direction_90d,
                trend_direction_12m=prepared.google_trend_direction_12m,
                seasonality_flag=prepared.seasonality_flag,
                trend_status=prepared.validation_status,
                trend_conflict_flag=prepared.trend_conflict_flag,
                result_link=f"https://trends.google.com/trends/explore?geo=US&q={quote_plus(keyword)}",
                screenshot_path=None,
                error_message=None,
            )
        return snapshots

    client = GoogleTrendsClient(integration_settings)
    cache: dict[str, GoogleTrendSnapshot] = {}
    for prepared, _ in processed_pairs:
        keyword = (prepared.primary_keyword or prepared.category or prepared.asin or "").strip()
        if not keyword:
            continue
        snapshot = cache.get(keyword)
        if snapshot is None:
            snapshot = client.fetch_keyword(keyword, geo="US")
            cache[keyword] = snapshot
        _apply_google_trend_snapshot(prepared, snapshot)
        snapshots[prepared.asin] = snapshot
    return snapshots


def _apply_google_trend_snapshot(prepared: PreparedRow, snapshot: GoogleTrendSnapshot) -> None:
    prepared.google_trend_direction_90d = snapshot.trend_direction_90d
    prepared.google_trend_direction_12m = snapshot.trend_direction_12m
    prepared.seasonality_flag = snapshot.seasonality_flag
    prepared.trend_conflict_flag = detect_trend_conflict(
        prepared.search_trend,
        snapshot.trend_direction_90d,
        snapshot.trend_direction_12m,
    )
    prepared.trend_score = compute_trend_score(
        prepared.search_trend,
        prepared.google_trend_direction_90d,
        prepared.google_trend_direction_12m,
    )
    prepared.total_score = quantize(
        prepared.demand_score * Decimal("0.30")
        + prepared.competition_score * Decimal("0.25")
        + prepared.trend_score * Decimal("0.20")
        + prepared.profit_score * Decimal("0.25")
    )
    prepared.grade = score_to_grade(prepared.total_score)
    passes_mvp = passes_mvp_rules(
        gate_status=prepared.gate_status,
        price=prepared.price,
        monthly_sales=prepared.monthly_sales,
        sales_growth=prepared.sales_growth,
        rating=prepared.rating,
        review_count=prepared.review_count,
        estimated_margin=prepared.estimated_margin,
        trend_direction=prepared.google_trend_direction_90d,
    )
    status, decision_result, decision_tags, decision_text = determine_decision(
        record={"new_hit_flag": prepared.source_type == SourceType.AMAZON_NEW_RELEASES},
        passes_mvp=passes_mvp,
        total_score=prepared.total_score,
        gate_status=prepared.gate_status,
        gate_reason_tags=prepared.gate_reason_tags,
        estimated_margin=prepared.estimated_margin,
    )
    prepared.current_status = status
    prepared.decision_result = decision_result
    prepared.decision_tags = decision_tags
    prepared.decision_text = decision_text
    prepared.is_priority = status in {ProductStatus.NEXT_ROUND, ProductStatus.RECOMMENDED}


def _build_cost_estimate(
    prepared: PreparedRow,
    product_id: int,
    *,
    parameter_version_id: int,
    fee_schedule_version_id: int,
    run_time: datetime,
) -> ProductCostEstimate:
    return ProductCostEstimate(
        product_id=product_id,
        parameter_version_id=parameter_version_id,
        fee_schedule_version_id=fee_schedule_version_id,
        product_cost_usd=prepared.product_cost_usd,
        product_cost_source="sample_executor_estimate",
        headhaul_cost_usd=prepared.headhaul_cost_usd,
        fba_fee_usd=prepared.fba_fee_usd,
        referral_fee_usd=prepared.referral_fee_usd,
        estimated_gross_margin=prepared.estimated_margin,
        margin_confidence=prepared.margin_confidence,
        is_manual_override=False,
        manual_override_reason=None,
        estimated_at=run_time + timedelta(minutes=15),
    )


def _build_score(prepared: PreparedRow, product_id: int, *, score_version: str) -> ProductScore:
    return ProductScore(
        product_id=product_id,
        demand_score=prepared.demand_score,
        competition_score=prepared.competition_score,
        trend_score=prepared.trend_score,
        profit_score=prepared.profit_score,
        total_score=prepared.total_score,
        grade=prepared.grade,
        score_version=score_version,
    )


def _build_push_batch(
    processed_pairs: list[tuple[PreparedRow, Product]],
    *,
    batch_date,
    daily_push_limit: int,
) -> Optional[PushBatch]:
    candidates = [
        (prepared, product)
        for prepared, product in processed_pairs
        if product.current_status in PUSHABLE_STATUSES and prepared.grade in {"S", "A"}
    ]
    if not candidates:
        return None

    candidates.sort(
        key=lambda item: (item[0].total_score, item[0].sales_growth or 0),
        reverse=True,
    )
    top_candidates = candidates[:daily_push_limit]
    batch = PushBatch(
        batch_date=batch_date,
        channel="system_inbox",
        candidate_count=len(top_candidates),
        sent_count=len(top_candidates),
        send_status=SendStatus.SUCCESS,
        snapshot_path=None,
    )
    batch.items = [
        PushBatchItem(
            product_id=product.id,
            rank_position=index,
            push_reason_summary=push_reason_summary(prepared),
        )
        for index, (prepared, product) in enumerate(top_candidates, start=1)
    ]
    return batch


def _task_scan_payload(task: TaskRun) -> dict[str, object]:
    payload = dict(task.payload or {})
    if "source_types" in payload or "force" in payload:
        return payload
    original_payload = payload.get("original_payload")
    if isinstance(original_payload, dict):
        merged = dict(original_payload)
        merged.update({"retry_of_task_run_id": payload.get("retry_of_task_run_id")})
        return merged
    return payload

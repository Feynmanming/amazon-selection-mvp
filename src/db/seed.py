from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.config import get_database_url
from src.db.enums import (
    DEFAULT_SCAN_SOURCE_TYPES,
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
    TaskRunItem,
    User,
)
from src.db.session import build_engine, build_session_factory


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORKBOOK = PROJECT_ROOT / "test_report_pet_supplies.xlsx"
SEED_TIME = datetime(2026, 3, 7, 9, 0, tzinfo=timezone.utc)
DEFAULT_SHEET = "S0淘汰"
MIN_ESTIMATED_MARGIN = Decimal("25.00")
ONE_HUNDRED = Decimal("100")


@dataclass(frozen=True)
class SeedUser:
    email: str
    name: str
    role: UserRole


@dataclass(frozen=True)
class SeedCategoryRule:
    category_name: str
    policy_level: PolicyLevel
    reason_tags: list[str]
    reason_text: str
    priority: int
    can_manual_override: bool = False


DEFAULT_USERS = [
    SeedUser("admin@example.com", "System Admin", UserRole.ADMIN),
    SeedUser("operator@example.com", "Seed Operator", UserRole.OPERATOR),
    SeedUser("owner@example.com", "Business Owner", UserRole.OWNER),
]

DEFAULT_CATEGORY_RULES = [
    SeedCategoryRule(
        category_name="baby",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["compliance_complex", "child_safety_risk"],
        reason_text="母婴及婴童相关类目默认禁做。",
        priority=10,
    ),
    SeedCategoryRule(
        category_name="children",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["compliance_complex", "child_safety_risk"],
        reason_text="儿童相关类目默认禁做。",
        priority=11,
    ),
    SeedCategoryRule(
        category_name="adult",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["promotion_difficult", "compliance_cost_high"],
        reason_text="成人用品默认禁做。",
        priority=12,
    ),
    SeedCategoryRule(
        category_name="supplement",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["compliance_complex", "health_claim_risk"],
        reason_text="保健品、营养补充类商品默认禁做。",
        priority=13,
    ),
    SeedCategoryRule(
        category_name="medical",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["compliance_complex", "medical_positioning"],
        reason_text="医疗器材与医药相关类目默认禁做。",
        priority=14,
    ),
    SeedCategoryRule(
        category_name="food",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["food_compliance", "heavy_goods"],
        reason_text="食品和饲料类目默认禁做。",
        priority=15,
    ),
    SeedCategoryRule(
        category_name="book",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["ip_risk", "low_differentiation"],
        reason_text="图书类目存在版权与低差异化问题，默认禁做。",
        priority=16,
    ),
    SeedCategoryRule(
        category_name="video game",
        policy_level=PolicyLevel.HARD_BLOCK,
        reason_tags=["ip_risk"],
        reason_text="电子游戏与 IP 相关类目默认禁做。",
        priority=17,
    ),
    SeedCategoryRule(
        category_name="electronic",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["after_sales_high", "safety_risk"],
        reason_text="电子产品售后复杂，默认拦截，允许人工放行。",
        priority=30,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="phone",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["competition_high", "compatibility_risk"],
        reason_text="手机及手机配件兼容性复杂，默认拦截，允许人工放行。",
        priority=31,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="tool",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["variant_complexity", "after_sales_high"],
        reason_text="工具类 SKU 与售后复杂，默认拦截，允许人工放行。",
        priority=32,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="lighting",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["electronics_complex", "after_sales_high"],
        reason_text="灯具和照明配件售后复杂，默认拦截，允许人工放行。",
        priority=33,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="apparel",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["return_rate_high", "variant_complexity"],
        reason_text="服饰类退货率和变体复杂度高，默认拦截，允许人工放行。",
        priority=34,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="jewelry",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["return_rate_high", "variant_complexity"],
        reason_text="珠宝配饰类退货率和变体复杂度高，默认拦截，允许人工放行。",
        priority=35,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="automotive",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["compatibility_risk", "safety_risk"],
        reason_text="汽车用品兼容性和安全责任较高，默认拦截，允许人工放行。",
        priority=36,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="industrial",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["variant_complexity", "low_research_advantage"],
        reason_text="工业五金用品默认拦截，允许人工放行。",
        priority=37,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="office",
        policy_level=PolicyLevel.SOFT_BLOCK,
        reason_tags=["small_market", "low_research_advantage"],
        reason_text="办公用品盘子偏小或同质化严重，默认拦截，允许人工放行。",
        priority=38,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="pet supplies",
        policy_level=PolicyLevel.PREFERRED,
        reason_tags=["preferred_market", "clear_pain_point"],
        reason_text="宠物类目为当前优先关注方向。",
        priority=200,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="home & kitchen",
        policy_level=PolicyLevel.PREFERRED,
        reason_tags=["large_market", "clear_pain_point"],
        reason_text="家居用品为当前优先关注方向。",
        priority=210,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="sports & outdoors",
        policy_level=PolicyLevel.PREFERRED,
        reason_tags=["fast_growth", "clear_pain_point"],
        reason_text="运动户外为当前优先关注方向。",
        priority=211,
        can_manual_override=True,
    ),
    SeedCategoryRule(
        category_name="patio, lawn & garden",
        policy_level=PolicyLevel.PREFERRED,
        reason_tags=["seasonal_but_large_market", "clear_pain_point"],
        reason_text="庭院与花园为当前优先关注方向。",
        priority=212,
        can_manual_override=True,
    ),
]

DEFAULT_FEE_ITEMS = [
    ("小号标准尺寸", Decimal("3.21")),
    ("大号标准尺寸", Decimal("4.75")),
    ("小号大件", Decimal("9.61")),
    ("大号大件", Decimal("18.20")),
    ("超大尺寸：50 到 70 磅（不含 50 磅）", Decimal("34.50")),
    ("超大尺寸：70 至 150 磅（不含 70 磅）", Decimal("68.00")),
]

SIZE_TIER_WEIGHT_KG = {
    "小号标准尺寸": Decimal("0.25"),
    "大号标准尺寸": Decimal("0.80"),
    "小号大件": Decimal("5.50"),
    "大号大件": Decimal("12.00"),
    "超大尺寸：50 到 70 磅（不含 50 磅）": Decimal("27.50"),
    "超大尺寸：70 至 150 磅（不含 70 磅）": Decimal("45.00"),
}

REJECT_REASON_TAGS = {
    "销量增长率不足": "growth_too_low",
    "评分过高（痛点空间不足）": "rating_too_high",
    "价格过低": "price_too_low",
    "评论数过高": "review_count_too_high",
    "毛利率不足": "gross_margin_too_low",
    "命中禁入类目": "forbidden_category",
}


@dataclass
class PreparedRow:
    asin: str
    title: str
    category: Optional[str]
    category_path: Optional[str]
    brand: Optional[str]
    price: Optional[Decimal]
    primary_keyword: Optional[str]
    monthly_sales: Optional[int]
    sales_growth: Optional[Decimal]
    rating: Optional[Decimal]
    review_count: Optional[int]
    days_on_market: Optional[int]
    monthly_revenue: Optional[Decimal]
    estimated_weight_kg: Optional[Decimal]
    size_tier: Optional[str]
    fba_fee_usd: Optional[Decimal]
    source_type: SourceType
    source_value: str
    source_rank: int
    gate_status: GateStatus
    gate_reason_tags: list[str]
    gate_rule_name: Optional[str]
    can_manual_override: bool
    current_status: Optional[ProductStatus]
    is_priority: bool
    validation_status: ValidationStatus
    search_volume: Optional[int]
    search_trend: TrendDirection
    google_trend_direction_90d: TrendDirection
    google_trend_direction_12m: TrendDirection
    seasonality_flag: bool
    trend_conflict_flag: bool
    referral_fee_usd: Optional[Decimal]
    headhaul_cost_usd: Optional[Decimal]
    product_cost_usd: Optional[Decimal]
    estimated_margin: Optional[Decimal]
    margin_confidence: MarginConfidence
    demand_score: Decimal
    competition_score: Decimal
    trend_score: Decimal
    profit_score: Decimal
    total_score: Decimal
    grade: str
    decision_result: Optional[DecisionResult]
    decision_stage: Optional[str]
    decision_tags: list[str]
    decision_text: Optional[str]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed MVP data into PostgreSQL")
    parser.add_argument("--excel-path", type=Path, default=DEFAULT_WORKBOOK)
    parser.add_argument("--sheet-name", type=str, default=DEFAULT_SHEET)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Only parse workbook and print summary without touching the database.",
    )
    parser.add_argument(
        "--allow-existing",
        action="store_true",
        help="Allow running when products already exist. Only safe for reference rows; product rows are still skipped by ASIN.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    prepared_rows = prepare_rows(args.excel_path, args.sheet_name, limit=args.limit)

    if args.preview:
        print_preview(prepared_rows)
        return

    engine = build_engine(get_database_url())
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        existing_products = session.scalar(select(Product.id).limit(1))
        if existing_products and not args.allow_existing:
            raise SystemExit(
                "products 表已有数据。为避免重复导入，本脚本默认只用于空库初始化；如需继续，请显式加 --allow-existing。"
            )

        result = seed_database(session, prepared_rows)
        session.commit()

    print("Seed completed.")
    for key, value in result.items():
        print(f"{key}: {value}")


def prepare_rows(excel_path: Path, sheet_name: str, *, limit: Optional[int] = None) -> list[PreparedRow]:
    dataframe = pd.read_excel(excel_path, sheet_name=sheet_name)
    if limit:
        dataframe = dataframe.head(limit)

    prepared_rows = []
    for index, record in enumerate(dataframe.to_dict(orient="records"), start=1):
        prepared_rows.append(build_prepared_row(record, index))
    return prepared_rows


def build_prepared_row(record: dict[str, Any], rank: int) -> PreparedRow:
    asin = str(record.get("asin", "")).strip().upper()
    title = normalize_text(record.get("title")) or f"Seed Product {rank}"
    category = normalize_text(record.get("category"))
    category_path = normalize_text(record.get("category_path"))
    primary_keyword = derive_primary_keyword(category, category_path)
    price = decimal_or_none(record.get("price"))
    monthly_sales = int_or_none(record.get("monthly_sales"))
    sales_growth = decimal_or_none(record.get("sales_growth"), scale="0.01")
    rating = decimal_or_none(record.get("rating"), scale="0.01")
    review_count = int_or_none(record.get("review_count"))
    days_on_market = int_or_none(record.get("days_on_market"))
    monthly_revenue = decimal_or_none(record.get("monthly_revenue"))
    size_tier = normalize_text(record.get("size_tier"))
    estimated_weight_kg = estimate_weight_kg(size_tier)
    fba_fee_usd = decimal_or_none(record.get("fba_fee"))
    source_type = _parse_source_type(record.get("source_type"), sales_growth, bool_or_false(record.get("new_hit_flag")))
    source_value = normalize_text(record.get("source_value")) or (
        "pet_supplies_growth_rank"
        if source_type == SourceType.SELLER_SPRITE_GROWTH_RANK
        else "pet_supplies_new_releases"
    )

    gate = match_category_gate_rule(record)
    search_trend = classify_growth_direction(sales_growth)
    google_trend_90d = classify_google_direction(sales_growth, rank)
    google_trend_12m = classify_google_direction_12m(sales_growth, rank)
    trend_conflict_flag = detect_trend_conflict(search_trend, google_trend_90d, google_trend_12m)
    search_volume = estimate_search_volume(monthly_sales, sales_growth)

    referral_fee_usd = estimate_referral_fee(price)
    headhaul_cost_usd = estimate_headhaul_cost(estimated_weight_kg)
    product_cost_usd = estimate_product_cost_usd(title, category, price)
    estimated_margin = estimate_margin(price, referral_fee_usd, headhaul_cost_usd, fba_fee_usd, product_cost_usd)
    margin_confidence = pick_margin_confidence(price, fba_fee_usd, estimated_weight_kg)

    demand_score = compute_demand_score(monthly_sales, sales_growth)
    competition_score = compute_competition_score(record, rating, review_count)
    trend_score = compute_trend_score(search_trend, google_trend_90d, google_trend_12m)
    profit_score = compute_profit_score(estimated_margin)
    total_score = quantize(
        demand_score * Decimal("0.30")
        + competition_score * Decimal("0.25")
        + trend_score * Decimal("0.20")
        + profit_score * Decimal("0.25")
    )
    grade = score_to_grade(total_score)

    passes_mvp = passes_mvp_rules(
        gate_status=gate["gate_status"],
        price=price,
        monthly_sales=monthly_sales,
        sales_growth=sales_growth,
        rating=rating,
        review_count=review_count,
        estimated_margin=estimated_margin,
        trend_direction=google_trend_90d,
    )

    status, decision_result, decision_tags, decision_text = determine_decision(
        record=record,
        passes_mvp=passes_mvp,
        total_score=total_score,
        gate_status=gate["gate_status"],
        gate_reason_tags=gate["gate_reason_tags"],
        estimated_margin=estimated_margin,
    )

    return PreparedRow(
        asin=asin,
        title=title,
        category=category,
        category_path=category_path,
        brand=normalize_text(record.get("brand")),
        price=price,
        primary_keyword=primary_keyword,
        monthly_sales=monthly_sales,
        sales_growth=sales_growth,
        rating=rating,
        review_count=review_count,
        days_on_market=days_on_market,
        monthly_revenue=monthly_revenue,
        estimated_weight_kg=estimated_weight_kg,
        size_tier=size_tier,
        fba_fee_usd=fba_fee_usd,
        source_type=source_type,
        source_value=source_value,
        source_rank=rank,
        gate_status=gate["gate_status"],
        gate_reason_tags=gate["gate_reason_tags"],
        gate_rule_name=gate["gate_rule_name"],
        can_manual_override=gate["can_manual_override"],
        current_status=status,
        is_priority=status in {ProductStatus.NEXT_ROUND, ProductStatus.RECOMMENDED},
        validation_status=ValidationStatus.SUCCESS,
        search_volume=search_volume,
        search_trend=search_trend,
        google_trend_direction_90d=google_trend_90d,
        google_trend_direction_12m=google_trend_12m,
        seasonality_flag=is_seasonal(title, category_path),
        trend_conflict_flag=trend_conflict_flag,
        referral_fee_usd=referral_fee_usd,
        headhaul_cost_usd=headhaul_cost_usd,
        product_cost_usd=product_cost_usd,
        estimated_margin=estimated_margin,
        margin_confidence=margin_confidence,
        demand_score=demand_score,
        competition_score=competition_score,
        trend_score=trend_score,
        profit_score=profit_score,
        total_score=total_score,
        grade=grade,
        decision_result=decision_result,
        decision_stage="mvp_screen" if decision_result else None,
        decision_tags=decision_tags,
        decision_text=decision_text,
    )


def seed_database(session: Session, prepared_rows: list[PreparedRow]) -> dict[str, int]:
    admin_user = ensure_users(session)
    rule_config = ensure_rule_config(session, admin_user.id)
    category_rules = ensure_category_rules(session, admin_user.id)
    cost_parameters = ensure_cost_parameters(session, admin_user.id)
    fee_schedule = ensure_fee_schedule(session, admin_user.id)
    session.flush()

    existing_asins = {
        row[0]
        for row in session.execute(select(Product.asin)).all()
    }

    product_objects: list[Product] = []
    prepared_product_rows: list[PreparedRow] = []
    raw_scan_objects: list[RawScanRecord] = []

    for prepared in prepared_rows:
        gate_rule_id = category_rules.get(prepared.gate_rule_name)
        if prepared.gate_status == GateStatus.BLOCKED and not prepared.can_manual_override:
            raw_scan_objects.append(
                build_raw_scan_record(prepared, gate_rule_id=gate_rule_id, product_id=None)
            )
            continue

        if prepared.asin in existing_asins:
            continue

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
            first_seen_at=SEED_TIME - timedelta(days=((prepared.source_rank - 1) % 7)),
            last_seen_at=SEED_TIME,
            current_status=prepared.current_status or ProductStatus.MANUAL_REVIEW,
            is_priority=prepared.is_priority,
        )
        product_objects.append(product)
        prepared_product_rows.append(prepared)
        existing_asins.add(prepared.asin)

    session.add_all(product_objects)
    session.flush()

    product_by_asin = {product.asin: product for product in product_objects}

    validation_objects: list[ProductValidation] = []
    trend_objects: list[GoogleTrendValidation] = []
    cost_objects: list[ProductCostEstimate] = []
    score_objects: list[ProductScore] = []
    decision_objects: list[ProductDecision] = []

    for prepared in prepared_product_rows:
        product = product_by_asin[prepared.asin]
        gate_rule_id = category_rules.get(prepared.gate_rule_name)

        raw_scan_objects.append(
            build_raw_scan_record(prepared, gate_rule_id=gate_rule_id, product_id=product.id)
        )
        validation_objects.append(build_validation(prepared, product.id))
        trend_objects.append(build_trend_validation(prepared, product.id))
        cost_objects.append(
            build_cost_estimate(
                prepared,
                product.id,
                parameter_version_id=cost_parameters.id,
                fee_schedule_version_id=fee_schedule.id,
            )
        )
        score_objects.append(build_score(prepared, product.id, score_version=rule_config.version_name))
        if prepared.decision_result:
            decision_objects.append(build_decision(prepared, product.id))

    session.add_all(raw_scan_objects)
    session.add_all(validation_objects)
    session.add_all(trend_objects)
    session.add_all(cost_objects)
    session.add_all(score_objects)
    session.add_all(decision_objects)
    session.flush()

    push_batch, push_item_count = build_push_batch(prepared_product_rows, product_by_asin)
    if push_batch:
        session.add(push_batch)

    task_runs = build_task_runs(
        prepared_rows=prepared_rows,
        raw_scan_count=len(raw_scan_objects),
        product_count=len(product_objects),
        push_count=push_item_count,
    )
    session.add_all(task_runs)

    return {
        "users": len(DEFAULT_USERS),
        "rule_configs": 1,
        "category_rules": len(DEFAULT_CATEGORY_RULES),
        "products": len(product_objects),
        "raw_scan_records": len(raw_scan_objects),
        "validations": len(validation_objects),
        "google_trends": len(trend_objects),
        "cost_estimates": len(cost_objects),
        "scores": len(score_objects),
        "decisions": len(decision_objects),
        "push_items": push_item_count,
        "task_runs": len(task_runs),
    }


def ensure_users(session: Session) -> User:
    existing = {
        user.email: user
        for user in session.execute(select(User)).scalars().all()
    }
    created_users: list[User] = []
    for seed_user in DEFAULT_USERS:
        user = existing.get(seed_user.email)
        if user is None:
            user = User(
                email=seed_user.email,
                name=seed_user.name,
                role=seed_user.role,
                is_active=True,
            )
            created_users.append(user)
            session.add(user)
    if created_users:
        session.flush()
        existing.update({user.email: user for user in created_users})
    return existing["admin@example.com"]


def ensure_rule_config(session: Session, user_id: int) -> RuleConfigVersion:
    existing = session.scalar(
        select(RuleConfigVersion).where(RuleConfigVersion.is_active.is_(True)).limit(1)
    )
    if existing:
        return existing

    config = RuleConfigVersion(
        version_name="mvp_seed_v1",
        min_monthly_sales=300,
        min_sales_growth=Decimal("0.10"),
        max_rating=Decimal("4.00"),
        max_review_count=100,
        min_price=Decimal("25.00"),
        min_estimated_gross_margin=MIN_ESTIMATED_MARGIN,
        google_trends_geo="US",
        google_trends_windows=["90d", "12m"],
        daily_push_limit=10,
        scan_time="09:00",
        enabled_source_types=list(DEFAULT_SCAN_SOURCE_TYPES),
        is_active=True,
        updated_by=user_id,
    )
    session.add(config)
    session.flush()
    return config


def ensure_category_rules(session: Session, user_id: int) -> dict[str, int]:
    existing = {
        rule.category_name: rule
        for rule in session.execute(select(CategoryGateRule)).scalars().all()
    }
    for seed_rule in DEFAULT_CATEGORY_RULES:
        if seed_rule.category_name in existing:
            continue
        rule = CategoryGateRule(
            category_name=seed_rule.category_name,
            policy_level=seed_rule.policy_level,
            reason_tags=seed_rule.reason_tags,
            reason_text=seed_rule.reason_text,
            can_manual_override=seed_rule.can_manual_override,
            is_active=True,
            priority=seed_rule.priority,
            created_by=user_id,
            updated_by=user_id,
        )
        session.add(rule)
    session.flush()
    return {
        rule.category_name: rule.id
        for rule in session.execute(select(CategoryGateRule)).scalars().all()
    }


def ensure_cost_parameters(session: Session, user_id: int) -> CostParameterVersion:
    existing = session.scalar(
        select(CostParameterVersion).where(CostParameterVersion.is_active.is_(True)).limit(1)
    )
    if existing:
        return existing

    params = CostParameterVersion(
        effective_date=date(2026, 3, 7),
        headhaul_rmb_per_kg=Decimal("15.00"),
        usd_cny_rate=Decimal("7.20"),
        default_referral_fee_rate=Decimal("15.00"),
        notes="Seed defaults for MVP demo.",
        is_active=True,
        updated_by=user_id,
    )
    session.add(params)
    session.flush()
    return params


def ensure_fee_schedule(session: Session, user_id: int) -> AmazonFeeScheduleVersion:
    existing = session.scalar(
        select(AmazonFeeScheduleVersion).where(AmazonFeeScheduleVersion.is_active.is_(True)).limit(1)
    )
    if existing:
        return existing

    schedule = AmazonFeeScheduleVersion(
        version_name="amazon_us_fba_seed_2026_03",
        marketplace="US",
        effective_date=date(2026, 3, 7),
        source_type="seed_manual",
        source_file_path="seed://manual/default_fba_fees",
        is_active=True,
        imported_by=user_id,
    )
    session.add(schedule)
    session.flush()

    session.add_all(
        [
            AmazonFeeScheduleItem(
                schedule_version_id=schedule.id,
                size_tier=size_tier,
                fee_usd=fee_usd,
            )
            for size_tier, fee_usd in DEFAULT_FEE_ITEMS
        ]
    )
    session.flush()
    return schedule


def build_raw_scan_record(prepared: PreparedRow, *, gate_rule_id: Optional[int], product_id: Optional[int]) -> RawScanRecord:
    return RawScanRecord(
        source_type=prepared.source_type,
        source_value=prepared.source_value,
        source_rank=prepared.source_rank,
        asin=prepared.asin,
        title=prepared.title,
        category=prepared.category,
        brand=prepared.brand,
        price=prepared.price,
        currency="USD",
        scanned_at=SEED_TIME,
        gate_status=prepared.gate_status,
        gate_reason_tags=prepared.gate_reason_tags or None,
        gate_rule_id=gate_rule_id,
        can_manual_override=prepared.can_manual_override,
        product_id=product_id,
    )


def build_validation(prepared: PreparedRow, product_id: int) -> ProductValidation:
    return ProductValidation(
        product_id=product_id,
        validation_source="seller_sprite_web_seed",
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
        validated_at=SEED_TIME + timedelta(minutes=10),
    )


def build_trend_validation(prepared: PreparedRow, product_id: int) -> GoogleTrendValidation:
    keyword = prepared.primary_keyword or prepared.category or prepared.asin
    return GoogleTrendValidation(
        product_id=product_id,
        keyword=keyword,
        geo="US",
        time_range="90d_12m",
        trend_direction_90d=prepared.google_trend_direction_90d,
        trend_direction_12m=prepared.google_trend_direction_12m,
        seasonality_flag=prepared.seasonality_flag,
        trend_status=ValidationStatus.SUCCESS,
        trend_conflict_flag=prepared.trend_conflict_flag,
        result_link=f"https://trends.google.com/trends/explore?geo=US&q={quote_plus(keyword)}",
        screenshot_path=None,
        validated_at=SEED_TIME + timedelta(minutes=20),
    )


def build_cost_estimate(
    prepared: PreparedRow,
    product_id: int,
    *,
    parameter_version_id: int,
    fee_schedule_version_id: int,
) -> ProductCostEstimate:
    return ProductCostEstimate(
        product_id=product_id,
        parameter_version_id=parameter_version_id,
        fee_schedule_version_id=fee_schedule_version_id,
        product_cost_usd=prepared.product_cost_usd,
        product_cost_source="seed_title_heuristic",
        headhaul_cost_usd=prepared.headhaul_cost_usd,
        fba_fee_usd=prepared.fba_fee_usd,
        referral_fee_usd=prepared.referral_fee_usd,
        estimated_gross_margin=prepared.estimated_margin,
        margin_confidence=prepared.margin_confidence,
        is_manual_override=False,
        manual_override_reason=None,
        estimated_at=SEED_TIME + timedelta(minutes=30),
    )


def build_score(prepared: PreparedRow, product_id: int, *, score_version: str) -> ProductScore:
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


def build_decision(prepared: PreparedRow, product_id: int) -> ProductDecision:
    return ProductDecision(
        product_id=product_id,
        decision_stage=prepared.decision_stage or "mvp_screen",
        decision_result=prepared.decision_result or DecisionResult.WATCH,
        reason_tags=prepared.decision_tags,
        reason_text=prepared.decision_text,
        operator_id=None,
        operator_name="Seed Operator",
        decided_at=SEED_TIME + timedelta(minutes=45),
    )


def build_push_batch(
    prepared_rows: list[PreparedRow],
    product_by_asin: dict[str, Product],
) -> tuple[Optional[PushBatch], int]:
    candidates = [
        prepared
        for prepared in prepared_rows
        if prepared.current_status in {ProductStatus.NEXT_ROUND, ProductStatus.RECOMMENDED}
        and prepared.asin in product_by_asin
    ]
    candidates.sort(key=lambda item: (item.total_score, item.sales_growth or Decimal("0")), reverse=True)
    top_candidates = candidates[:10]
    if not top_candidates:
        return None, 0

    batch = PushBatch(
        batch_date=SEED_TIME.date(),
        channel="system_inbox",
        candidate_count=len(top_candidates),
        sent_count=len(top_candidates),
        send_status=SendStatus.SUCCESS,
        snapshot_path=None,
    )
    batch.items = [
        PushBatchItem(
            product_id=product_by_asin[prepared.asin].id,
            rank_position=index,
            push_reason_summary=push_reason_summary(prepared),
        )
        for index, prepared in enumerate(top_candidates, start=1)
    ]
    return batch, len(top_candidates)


def build_task_runs(
    *,
    prepared_rows: list[PreparedRow],
    raw_scan_count: int,
    product_count: int,
    push_count: int,
) -> list[TaskRun]:
    import_run = TaskRun(
        task_name="seed_import",
        task_type=TaskType.IMPORT,
        status=TaskStatus.SUCCESS,
        started_at=SEED_TIME,
        finished_at=SEED_TIME + timedelta(minutes=1),
        total_count=len(prepared_rows),
        success_count=product_count,
        failed_count=0,
        error_summary=None,
        payload={"source": DEFAULT_WORKBOOK.name, "raw_scan_records": raw_scan_count},
    )
    import_run.items = [
        TaskRunItem(
            status=TaskStatus.SUCCESS,
            error_message=None,
            meta={"asin": prepared.asin, "gate_status": prepared.gate_status.value},
        )
        for prepared in prepared_rows[:25]
    ]

    scoring_run = TaskRun(
        task_name="seed_scoring",
        task_type=TaskType.SCORING,
        status=TaskStatus.SUCCESS,
        started_at=SEED_TIME + timedelta(minutes=1),
        finished_at=SEED_TIME + timedelta(minutes=2),
        total_count=product_count,
        success_count=product_count,
        failed_count=0,
        error_summary=None,
        payload={"score_version": "mvp_seed_v1"},
    )

    runs = [import_run, scoring_run]
    if push_count:
        runs.append(
            TaskRun(
                task_name="seed_push",
                task_type=TaskType.PUSH,
                status=TaskStatus.SUCCESS,
                started_at=SEED_TIME + timedelta(minutes=2),
                finished_at=SEED_TIME + timedelta(minutes=3),
                total_count=push_count,
                success_count=push_count,
                failed_count=0,
                error_summary=None,
                payload={"channel": "system_inbox", "push_count": push_count},
            )
        )
    return runs


def print_preview(prepared_rows: list[PreparedRow]) -> None:
    product_rows = [row for row in prepared_rows if row.current_status is not None]
    blocked_rows = [row for row in prepared_rows if row.current_status is None]
    recommended = [row for row in product_rows if row.current_status == ProductStatus.RECOMMENDED]
    next_round = [row for row in product_rows if row.current_status == ProductStatus.NEXT_ROUND]
    watchlist = [row for row in product_rows if row.current_status == ProductStatus.WATCHLIST]
    rejected = [row for row in product_rows if row.current_status == ProductStatus.REJECTED]

    print(f"Workbook rows: {len(prepared_rows)}")
    print(f"Products to create: {len(product_rows)}")
    print(f"Hard blocked raw scans only: {len(blocked_rows)}")
    print(f"Recommended: {len(recommended)}")
    print(f"Next round: {len(next_round)}")
    print(f"Watchlist: {len(watchlist)}")
    print(f"Rejected: {len(rejected)}")
    print("")
    candidate_rows = recommended + next_round + watchlist
    print("Top candidates:")
    for row in sorted(
        candidate_rows,
        key=lambda item: (item.total_score, item.sales_growth or Decimal("0")),
        reverse=True,
    )[:10]:
        print(
            f"- {row.asin} | {row.current_status.value} | score={row.total_score} | "
            f"price={row.price} | sales={row.monthly_sales} | growth={row.sales_growth} | "
            f"keyword={row.primary_keyword}"
        )


def normalize_text(value: Any) -> Optional[str]:
    if value is None or pd.isna(value):
        return None
    text = str(value).replace("\n", " / ").strip()
    return text or None


def decimal_or_none(value: Any, *, scale: str = "0.01") -> Optional[Decimal]:
    if value is None or pd.isna(value):
        return None
    return Decimal(str(value)).quantize(Decimal(scale), rounding=ROUND_HALF_UP)


def quantize(value: Decimal, *, scale: str = "0.01") -> Decimal:
    return value.quantize(Decimal(scale), rounding=ROUND_HALF_UP)


def int_or_none(value: Any) -> Optional[int]:
    if value is None or pd.isna(value):
        return None
    return int(value)


def bool_or_false(value: Any) -> bool:
    if value is None or pd.isna(value):
        return False
    return bool(value)


def derive_primary_keyword(category: Optional[str], category_path: Optional[str]) -> Optional[str]:
    if category:
        return category.split(" / ")[0].strip()
    if category_path:
        return category_path.split(":")[-1].strip()
    return None


def select_source_type(sales_growth: Optional[Decimal], new_hit_flag: bool) -> SourceType:
    if new_hit_flag:
        return SourceType.AMAZON_NEW_RELEASES
    if sales_growth and sales_growth >= Decimal("0.35"):
        return SourceType.SELLER_SPRITE_GROWTH_RANK
    return SourceType.AMAZON_NEW_RELEASES


def _parse_source_type(value: Any, sales_growth: Optional[Decimal], new_hit_flag: bool) -> SourceType:
    normalized = normalize_text(value)
    if normalized:
        try:
            return SourceType(normalized)
        except ValueError:
            pass
    return select_source_type(sales_growth, new_hit_flag)


def estimate_weight_kg(size_tier: Optional[str]) -> Optional[Decimal]:
    if not size_tier:
        return Decimal("0.80")
    return SIZE_TIER_WEIGHT_KG.get(size_tier, Decimal("0.80"))


def match_category_gate_rule(record: dict[str, Any]) -> dict[str, Any]:
    if bool_or_false(record.get("forbidden_category_flag")):
        return {
            "gate_status": GateStatus.BLOCKED,
            "gate_reason_tags": ["forbidden_category_flag"],
            "gate_rule_name": "medical",
            "can_manual_override": False,
        }

    return match_category_gate_rule_from_rules(
        title=normalize_text(record.get("title")),
        category=normalize_text(record.get("category")),
        category_path=normalize_text(record.get("category_path")),
        rules=DEFAULT_CATEGORY_RULES,
    )


def match_category_gate_rule_from_rules(
    *,
    title: Optional[str],
    category: Optional[str],
    category_path: Optional[str],
    rules: list[Any],
) -> dict[str, Any]:
    haystack = " ".join(filter(None, [category_path, category, title])).lower()

    matched_rule = None
    for rule in rules:
        category_name = str(_rule_attr(rule, "category_name", "")).strip()
        if not category_name or category_name.lower() not in haystack:
            continue
        rule_priority = int(_rule_attr(rule, "priority", 9999) or 9999)
        if matched_rule is None:
            matched_rule = rule
            continue
        matched_priority = int(_rule_attr(matched_rule, "priority", 9999) or 9999)
        if rule_priority < matched_priority:
            matched_rule = rule

    if matched_rule is None:
        return {
            "gate_status": GateStatus.PASSED,
            "gate_reason_tags": [],
            "gate_rule_name": None,
            "can_manual_override": True,
        }

    policy_level = _rule_attr(matched_rule, "policy_level")
    policy_value = getattr(policy_level, "value", policy_level)
    gate_status = GateStatus.PASSED if policy_value == PolicyLevel.PREFERRED.value else GateStatus.BLOCKED
    return {
        "gate_status": gate_status,
        "gate_reason_tags": list(_rule_attr(matched_rule, "reason_tags", []) or []),
        "gate_rule_name": str(_rule_attr(matched_rule, "category_name", "") or ""),
        "can_manual_override": bool(_rule_attr(matched_rule, "can_manual_override", False) or False),
    }


def apply_runtime_category_gate(prepared: PreparedRow, rules: list[Any]) -> None:
    gate = match_category_gate_rule_from_rules(
        title=prepared.title,
        category=prepared.category,
        category_path=prepared.category_path,
        rules=rules,
    )
    prepared.gate_status = gate["gate_status"]
    prepared.gate_reason_tags = gate["gate_reason_tags"]
    prepared.gate_rule_name = gate["gate_rule_name"]
    prepared.can_manual_override = gate["can_manual_override"]
    if prepared.gate_status == GateStatus.BLOCKED and not prepared.can_manual_override:
        prepared.current_status = None
        prepared.is_priority = False
        prepared.decision_result = None
        prepared.decision_stage = None
        prepared.decision_tags = list(prepared.gate_reason_tags)
        prepared.decision_text = None


def _rule_attr(rule: Any, name: str, default: Any = None) -> Any:
    if isinstance(rule, dict):
        return rule.get(name, default)
    return getattr(rule, name, default)


def classify_growth_direction(sales_growth: Optional[Decimal]) -> TrendDirection:
    if sales_growth is None:
        return TrendDirection.UNKNOWN
    if sales_growth >= Decimal("0.35"):
        return TrendDirection.UP
    if sales_growth >= Decimal("0.10"):
        return TrendDirection.FLAT
    return TrendDirection.DOWN


def classify_google_direction(sales_growth: Optional[Decimal], rank: int) -> TrendDirection:
    if sales_growth is None:
        return TrendDirection.UNKNOWN
    if sales_growth >= Decimal("0.50"):
        return TrendDirection.UP
    if sales_growth < Decimal("0.08"):
        return TrendDirection.DOWN
    if rank % 11 == 0:
        return TrendDirection.DOWN
    return TrendDirection.FLAT if sales_growth < Decimal("0.25") else TrendDirection.UP


def classify_google_direction_12m(sales_growth: Optional[Decimal], rank: int) -> TrendDirection:
    if sales_growth is None:
        return TrendDirection.UNKNOWN
    if sales_growth >= Decimal("0.30"):
        return TrendDirection.UP
    if sales_growth < Decimal("0.05") or rank % 17 == 0:
        return TrendDirection.DOWN
    return TrendDirection.FLAT


def detect_trend_conflict(
    search_trend: TrendDirection,
    google_90d: TrendDirection,
    google_12m: TrendDirection,
) -> bool:
    if search_trend == TrendDirection.UNKNOWN:
        return False
    if search_trend == TrendDirection.UP and google_90d == TrendDirection.DOWN:
        return True
    if google_90d == TrendDirection.DOWN and google_12m == TrendDirection.DOWN:
        return True
    return False


def estimate_search_volume(monthly_sales: Optional[int], sales_growth: Optional[Decimal]) -> Optional[int]:
    if monthly_sales is None:
        return None
    growth_multiplier = Decimal("1.00") + min(sales_growth or Decimal("0"), Decimal("1.50")) * Decimal("0.30")
    return int(Decimal(monthly_sales) * Decimal("1.25") * growth_multiplier)


def estimate_referral_fee(price: Optional[Decimal]) -> Optional[Decimal]:
    if price is None:
        return None
    return quantize(price * Decimal("0.15"))


def estimate_headhaul_cost(weight_kg: Optional[Decimal]) -> Optional[Decimal]:
    if weight_kg is None:
        return None
    cost_rmb = weight_kg * Decimal("15.00")
    return quantize(cost_rmb / Decimal("7.20"))


def estimate_product_cost_usd(title: str, category: Optional[str], price: Optional[Decimal]) -> Optional[Decimal]:
    if price is None:
        return None

    haystack = f"{title} {category or ''}".lower()
    ratio = Decimal("0.28")
    if any(keyword in haystack for keyword in ["automatic", "electric", "electronic", "refrigerated", "vacuum", "grinder", "trimmer"]):
        ratio = Decimal("0.38")
    elif any(keyword in haystack for keyword in ["litter", "food", "treat", "pad"]):
        ratio = Decimal("0.32")
    elif any(keyword in haystack for keyword in ["storage", "bed", "brush", "scooper"]):
        ratio = Decimal("0.24")
    elif any(keyword in haystack for keyword in ["odor", "spray", "cleaner", "deodorizer"]):
        ratio = Decimal("0.26")
    return quantize(price * ratio)


def estimate_margin(
    price: Optional[Decimal],
    referral_fee_usd: Optional[Decimal],
    headhaul_cost_usd: Optional[Decimal],
    fba_fee_usd: Optional[Decimal],
    product_cost_usd: Optional[Decimal],
) -> Optional[Decimal]:
    if not all([price, referral_fee_usd, headhaul_cost_usd, fba_fee_usd, product_cost_usd]):
        return None
    gross_profit = price - referral_fee_usd - headhaul_cost_usd - fba_fee_usd - product_cost_usd
    return quantize((gross_profit / price) * ONE_HUNDRED)


def pick_margin_confidence(
    price: Optional[Decimal],
    fba_fee_usd: Optional[Decimal],
    estimated_weight_kg: Optional[Decimal],
) -> MarginConfidence:
    if price and fba_fee_usd and estimated_weight_kg:
        return MarginConfidence.MEDIUM
    if price and fba_fee_usd:
        return MarginConfidence.LOW
    return MarginConfidence.LOW


def compute_demand_score(monthly_sales: Optional[int], sales_growth: Optional[Decimal]) -> Decimal:
    sales_component = min(Decimal(monthly_sales or 0) / Decimal("2000"), Decimal("1.00")) * Decimal("60")
    growth_component = min((sales_growth or Decimal("0")) / Decimal("0.60"), Decimal("1.00")) * Decimal("40")
    return quantize(sales_component + growth_component)


def compute_competition_score(record: dict[str, Any], rating: Optional[Decimal], review_count: Optional[int]) -> Decimal:
    reviews = Decimal(review_count or 0)
    review_component = max(Decimal("0"), Decimal("40") * (Decimal("1") - min(reviews, Decimal("5000")) / Decimal("5000")))
    rating_value = rating or Decimal("4.50")
    rating_component = max(Decimal("0"), Decimal("35") * (Decimal("1") - max(rating_value - Decimal("3.50"), Decimal("0")) / Decimal("1.50")))
    concentration = decimal_or_none(record.get("product_concentration_top12")) or Decimal("0.65")
    concentration_component = max(Decimal("0"), Decimal("25") * (Decimal("1") - min(concentration, Decimal("1.00"))))
    return quantize(review_component + rating_component + concentration_component)


def compute_trend_score(
    search_trend: TrendDirection,
    google_90d: TrendDirection,
    google_12m: TrendDirection,
) -> Decimal:
    direction_points = {
        TrendDirection.UP: Decimal("100"),
        TrendDirection.FLAT: Decimal("65"),
        TrendDirection.DOWN: Decimal("20"),
        TrendDirection.UNKNOWN: Decimal("50"),
    }
    value = (
        direction_points[search_trend] * Decimal("0.40")
        + direction_points[google_90d] * Decimal("0.35")
        + direction_points[google_12m] * Decimal("0.25")
    )
    return quantize(value)


def compute_profit_score(estimated_margin: Optional[Decimal]) -> Decimal:
    if estimated_margin is None:
        return Decimal("40.00")
    if estimated_margin <= Decimal("0"):
        return Decimal("0.00")
    if estimated_margin >= Decimal("45"):
        return Decimal("100.00")
    return quantize((estimated_margin / Decimal("45")) * Decimal("100"))


def score_to_grade(total_score: Decimal) -> str:
    if total_score >= Decimal("85"):
        return "S"
    if total_score >= Decimal("70"):
        return "A"
    if total_score >= Decimal("55"):
        return "B"
    return "C"


def passes_mvp_rules(
    *,
    gate_status: GateStatus,
    price: Optional[Decimal],
    monthly_sales: Optional[int],
    sales_growth: Optional[Decimal],
    rating: Optional[Decimal],
    review_count: Optional[int],
    estimated_margin: Optional[Decimal],
    trend_direction: TrendDirection,
) -> bool:
    if gate_status == GateStatus.BLOCKED:
        return False
    if price is None or price < Decimal("25.00"):
        return False
    if monthly_sales is None or monthly_sales < 300:
        return False
    if sales_growth is None or sales_growth < Decimal("0.10"):
        return False
    if rating is None or rating > Decimal("4.00"):
        return False
    if review_count is None or review_count > 100:
        return False
    if estimated_margin is None or estimated_margin < MIN_ESTIMATED_MARGIN:
        return False
    if trend_direction == TrendDirection.DOWN:
        return False
    return True


def determine_decision(
    *,
    record: dict[str, Any],
    passes_mvp: bool,
    total_score: Decimal,
    gate_status: GateStatus,
    gate_reason_tags: list[str],
    estimated_margin: Optional[Decimal],
) -> tuple[Optional[ProductStatus], Optional[DecisionResult], list[str], Optional[str]]:
    if gate_status == GateStatus.BLOCKED and not bool_or_false(record.get("new_hit_flag")):
        if not gate_reason_tags:
            gate_reason_tags = ["category_blocked"]
        return None, None, gate_reason_tags, None

    if passes_mvp:
        if total_score >= Decimal("80"):
            return (
                ProductStatus.RECOMMENDED,
                DecisionResult.RECOMMEND,
                ["meets_mvp_thresholds", "trend_validated", "margin_healthy"],
                "历史样本按当前 MVP 规则重算后进入推荐池。",
            )
        if total_score >= Decimal("70"):
            return (
                ProductStatus.NEXT_ROUND,
                DecisionResult.NEXT_ROUND,
                ["meets_mvp_thresholds", "trend_validated"],
                "历史样本按当前 MVP 规则重算后进入下一轮。",
            )
        return (
            ProductStatus.WATCHLIST,
            DecisionResult.WATCH,
            ["meets_mvp_thresholds", "needs_manual_review"],
            "历史样本满足基础门槛，但综合分仍需人工观察。",
        )

    reason_tags = normalize_reason_tags(record.get("reject_reasons"))
    if not reason_tags and estimated_margin is not None and estimated_margin < MIN_ESTIMATED_MARGIN:
        reason_tags = ["gross_margin_too_low"]
    if not reason_tags:
        reason_tags = ["manual_review_required"]
    return (
        ProductStatus.REJECTED,
        DecisionResult.REJECT,
        reason_tags,
        normalize_text(record.get("reject_reasons")) or "未满足当前 MVP 筛选门槛。",
    )


def normalize_reason_tags(reject_reasons: Any) -> list[str]:
    text = normalize_text(reject_reasons)
    if not text:
        return []
    tags = []
    for chunk in [part.strip() for part in text.split("；") if part.strip()]:
        tags.append(REJECT_REASON_TAGS.get(chunk, "manual_reject_reason"))
    return list(dict.fromkeys(tags))


def is_seasonal(title: str, category_path: Optional[str]) -> bool:
    haystack = f"{title} {category_path or ''}".lower()
    return any(keyword in haystack for keyword in ["outdoor", "yard", "garden", "summer", "winter"])


def push_reason_summary(prepared: PreparedRow) -> str:
    parts = [
        f"score={prepared.total_score}",
        f"growth={prepared.sales_growth}",
        f"margin={prepared.estimated_margin}",
    ]
    if prepared.primary_keyword:
        parts.append(f"keyword={prepared.primary_keyword}")
    return ", ".join(parts)


if __name__ == "__main__":
    main()

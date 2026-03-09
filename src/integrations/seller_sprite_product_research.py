from __future__ import annotations

import argparse
import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from src.db.enums import SourceType
from src.integrations.capture_seller_sprite_product_research import capture_product_research
from src.integrations.config import IntegrationSettings, get_integration_settings

DIMENSION_TYPE_LABELS = {
    "SS": "小号标准尺寸",
    "LS": "大号标准尺寸",
    "SB": "小号大件",
    "LB": "大号大件",
    "ELO": "超大尺寸：0 至 50 磅",
    "EL5O": "超大尺寸：50 到 70 磅（不含 50 磅）",
    "EL7O": "超大尺寸：70 至 150 磅（不含 70 磅）",
    "EL15O": "超大尺寸：150 磅以上（不含 150 磅）",
    "O": "其他尺寸",
}

PRODUCT_RESEARCH_BOARD_PRESETS = {
    SourceType.SELLER_SPRITE_RND_NEW_RANK: {
        "recommendation_mode": "研发新品榜",
        "source_value": "seller_sprite_rnd_new_rank",
    },
    SourceType.SELLER_SPRITE_POTENTIAL_SINGLE_VARIANT: {
        "recommendation_mode": "潜力单变体",
        "source_value": "seller_sprite_potential_single_variant",
    },
    SourceType.SELLER_SPRITE_GROWTH_RANK: {
        "recommendation_mode": "销量飙升榜",
        "source_value": "seller_sprite_sales_surge_rank",
    },
    SourceType.SELLER_SPRITE_POTENTIAL_MARKET: {
        "recommendation_mode": "潜力市场",
        "source_value": "seller_sprite_potential_market",
    },
    SourceType.SELLER_SPRITE_UNMET_MARKET: {
        "recommendation_mode": "未被满足的市场",
        "source_value": "seller_sprite_unmet_market",
    },
}


class SellerSpriteProductResearchScanner:
    def __init__(self, settings: IntegrationSettings) -> None:
        self.settings = settings

    def fetch_growth_rank_records(self, *, limit: int) -> list[dict[str, Any]]:
        return self.fetch_records(SourceType.SELLER_SPRITE_GROWTH_RANK, limit=limit)

    def fetch_records(self, source_type: SourceType, *, limit: int) -> list[dict[str, Any]]:
        preset = PRODUCT_RESEARCH_BOARD_PRESETS.get(source_type)
        if preset is None:
            raise ValueError(f"unsupported SellerSprite source_type: {source_type.value}")
        captured, _ = capture_product_research(
            settings=self.settings,
            profile=self.settings.seller_sprite_chrome_profile_name,
            headless=self.settings.seller_sprite_headless,
            use_profile=not self.settings.seller_sprite_headless,
            wait_ms=8000,
            click_search=True,
            recommendation_mode=preset["recommendation_mode"],
            save_artifacts=False,
        )
        response = captured.get("product_research_search") or {}
        data = response.get("json", {}).get("data") or {}
        items = data.get("items") or []
        return [
            _map_item_to_record(
                item,
                source_type=source_type,
                source_value=preset["source_value"],
                source_rank=index,
            )
            for index, item in enumerate(items[:limit], start=1)
        ]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch SellerSprite product-research records.")
    parser.add_argument("--limit", type=int, default=20, help="How many records to fetch.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_integration_settings()
    scanner = SellerSpriteProductResearchScanner(settings)
    records = scanner.fetch_growth_rank_records(limit=args.limit)
    print(json.dumps(records[: min(len(records), 5)], ensure_ascii=False, indent=2, default=str))
    print(f"fetched_records={len(records)}")


def _map_item_to_record(
    item: dict[str, Any],
    *,
    source_type: SourceType,
    source_value: str,
    source_rank: int,
) -> dict[str, Any]:
    price = _decimal_or_none(item.get("price"))
    monthly_sales = _int_or_none(item.get("amzUnit")) or _int_or_none(item.get("estimatedSales"))
    sales_growth = _derive_sales_growth(item)
    monthly_revenue = _decimal_or_none(item.get("totalAmount"))
    if monthly_revenue is None and price is not None and monthly_sales is not None:
        monthly_revenue = _quantize(price * Decimal(monthly_sales))

    return {
        "asin": _normalize_text(item.get("asin")),
        "title": _normalize_text(item.get("title")) or f"SellerSprite Candidate {source_rank}",
        "category": _normalize_text(item.get("categoryName")),
        "category_path": _normalize_text(item.get("nodeLabelPathLocale") or item.get("nodeLabelPath")),
        "brand": _normalize_text(item.get("brand")),
        "price": price,
        "monthly_sales": monthly_sales,
        "sales_growth": sales_growth,
        "rating": _decimal_or_none(item.get("rating")),
        "review_count": _int_or_none(item.get("reviews")),
        "days_on_market": _int_or_none(item.get("availableDays")),
        "monthly_revenue": monthly_revenue,
        "size_tier": _map_size_tier(item.get("pkgDimensionType") or item.get("dimensionType")),
        "fba_fee": _decimal_or_none(item.get("fba")),
        "new_hit_flag": bool(item.get("newRelease")),
        "forbidden_category_flag": False,
        "product_concentration_top12": None,
        "reject_reasons": None,
        "source_type": source_type.value,
        "source_value": source_value,
        "source_rank": source_rank,
    }


def _derive_sales_growth(item: dict[str, Any]) -> Optional[Decimal]:
    trend_rows = item.get("amzUnitTrends") or []
    if not isinstance(trend_rows, list) or len(trend_rows) < 2:
        return None
    normalized_rows: list[tuple[str, Decimal]] = []
    for row in trend_rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("dk") or "").strip()
        sales = _decimal_or_none(row.get("sales"))
        if not key or sales is None:
            continue
        normalized_rows.append((key, sales))
    normalized_rows.sort(key=lambda pair: pair[0])
    if len(normalized_rows) < 2:
        return None
    previous = normalized_rows[-2][1]
    current = normalized_rows[-1][1]
    if previous <= 0:
        return None
    return _quantize((current - previous) / previous)


def _map_size_tier(value: Any) -> Optional[str]:
    code = _normalize_text(value)
    if not code:
        return None
    return DIMENSION_TYPE_LABELS.get(code, code)


def _normalize_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).replace("\n", " / ").strip()
    return text or None


def _decimal_or_none(value: Any) -> Optional[Decimal]:
    if value in {None, ""}:
        return None
    try:
        return _quantize(Decimal(str(value)))
    except Exception:
        return None


def _int_or_none(value: Any) -> Optional[int]:
    if value in {None, ""}:
        return None
    try:
        return int(Decimal(str(value)))
    except Exception:
        return None


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


if __name__ == "__main__":
    main()

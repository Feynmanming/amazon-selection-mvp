from __future__ import annotations

import json
import os
import sys
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db.enums import SourceType
from src.integrations.config import get_integration_settings
from src.integrations.google_trends import GoogleTrendsClient
from src.integrations.seller_sprite_product_research import SellerSpriteProductResearchScanner
from src.integrations.seller_sprite_rpa import SellerSpriteRPAValidator
from src.integrations.types import ScanCandidate


def main() -> None:
    settings = get_integration_settings()
    scan_result = check_seller_sprite_scan(settings)
    validation_result = check_seller_sprite_validation(settings)
    trends_result = check_google_trends(settings)
    payload = {
        "seller_sprite_scan": scan_result,
        "seller_sprite_validation": validation_result,
        "google_trends": trends_result,
        "overall": {
            "seller_sprite_scan_ok": scan_result["ok"],
            "seller_sprite_validation_ok": validation_result["ok"],
            "google_trends_ok": trends_result["ok"],
        },
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default))


def check_seller_sprite_scan(settings) -> dict[str, object]:
    scanner = SellerSpriteProductResearchScanner(settings)
    records = scanner.fetch_growth_rank_records(limit=5)
    first = records[0] if records else {}
    return {
        "ok": bool(records),
        "count": len(records),
        "first_asin": first.get("asin"),
        "first_title": first.get("title"),
        "first_growth": first.get("sales_growth"),
    }


def check_seller_sprite_validation(settings) -> dict[str, object]:
    validator = SellerSpriteRPAValidator(settings)
    candidate = ScanCandidate(
        asin=os.getenv("LIVE_CHECK_ASIN", "B0CT9R7WN5"),
        title="Live validation check",
        source_type=SourceType.AMAZON_NEW_RELEASES,
        source_value="live_check",
        source_rank=1,
    )
    snapshot = validator.validate_candidate(candidate)
    return {
        "ok": snapshot.monthly_sales is not None and snapshot.review_count is not None,
        "asin": candidate.asin,
        "monthly_sales": snapshot.monthly_sales,
        "sales_growth": snapshot.sales_growth,
        "rating": snapshot.rating,
        "review_count": snapshot.review_count,
        "days_on_market": snapshot.days_on_market,
        "monthly_revenue": snapshot.monthly_revenue,
        "size_tier": snapshot.size_tier,
        "fba_fee": snapshot.fba_fee,
        "category_path": snapshot.category_path,
    }


def check_google_trends(settings) -> dict[str, object]:
    client = GoogleTrendsClient(settings)
    keyword = os.getenv("LIVE_CHECK_KEYWORD", "pet grooming brush")
    snapshot = client.fetch_keyword(keyword, geo="US")
    return {
        "ok": snapshot.trend_status.value in {"success", "manual_override"},
        "keyword": keyword,
        "status": snapshot.trend_status.value,
        "source": snapshot.source,
        "trend_direction_90d": snapshot.trend_direction_90d.value,
        "trend_direction_12m": snapshot.trend_direction_12m.value,
        "seasonality_flag": snapshot.seasonality_flag,
        "trend_conflict_flag": snapshot.trend_conflict_flag,
        "error_message": snapshot.error_message,
        "result_link": snapshot.result_link,
    }


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


if __name__ == "__main__":
    main()

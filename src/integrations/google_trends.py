from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from src.db.enums import TrendDirection, ValidationStatus
from src.integrations.config import IntegrationSettings, get_integration_settings
from src.integrations.seller_sprite_keyword_trends import SellerSpriteKeywordTrendClient


BASE_URL = "https://trends.google.com/trends"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
)


@dataclass(frozen=True)
class GoogleTrendSnapshot:
    keyword: str
    geo: str
    trend_direction_90d: TrendDirection
    trend_direction_12m: TrendDirection
    seasonality_flag: bool
    trend_status: ValidationStatus
    trend_conflict_flag: bool
    result_link: str
    source: str = "google_trends"
    screenshot_path: Optional[str] = None
    error_message: Optional[str] = None


class GoogleTrendsClient:
    def __init__(self, settings: Optional[IntegrationSettings] = None) -> None:
        self.settings = settings or get_integration_settings()

    def fetch_keyword(self, keyword: str, *, geo: str = "US") -> GoogleTrendSnapshot:
        keyword = keyword.strip()
        result_link = f"{BASE_URL}/explore?geo={geo}&q={quote_plus(keyword)}"
        google_error: Optional[str] = None
        try:
            try:
                values_90d = _fetch_timeseries(keyword, geo=geo, time_range="today 3-m")
                values_12m = _fetch_timeseries(keyword, geo=geo, time_range="today 12-m")
            except Exception:
                values_90d = _fetch_timeseries_browser(keyword, geo=geo, time_range="today 3-m")
                values_12m = _fetch_timeseries_browser(keyword, geo=geo, time_range="today 12-m")
            direction_90d = _classify_direction(values_90d)
            direction_12m = _classify_direction(values_12m)
            seasonality_flag = _detect_seasonality(values_12m)
            trend_conflict_flag = direction_90d == TrendDirection.DOWN and direction_12m == TrendDirection.UP
            return GoogleTrendSnapshot(
                keyword=keyword,
                geo=geo,
                trend_direction_90d=direction_90d,
                trend_direction_12m=direction_12m,
                seasonality_flag=seasonality_flag,
                trend_status=ValidationStatus.SUCCESS,
                trend_conflict_flag=trend_conflict_flag,
                result_link=result_link,
            )
        except Exception as exc:
            google_error = str(exc)

        try:
            fallback = SellerSpriteKeywordTrendClient(self.settings).fetch_keyword(keyword)
            direction_90d = _classify_direction(_slice_last(fallback.trends, 3))
            direction_12m = _classify_direction(_slice_last(fallback.trends, 12))
            seasonality_flag = _detect_seasonality(_slice_last(fallback.trends, 12))
            trend_conflict_flag = direction_90d == TrendDirection.DOWN and direction_12m == TrendDirection.UP
            return GoogleTrendSnapshot(
                keyword=keyword,
                geo=geo,
                trend_direction_90d=direction_90d,
                trend_direction_12m=direction_12m,
                seasonality_flag=seasonality_flag,
                trend_status=ValidationStatus.MANUAL_OVERRIDE,
                trend_conflict_flag=trend_conflict_flag,
                result_link=fallback.result_link,
                source="seller_sprite_keyword_trends_fallback",
                error_message=_compose_error_message(
                    "Google Trends 不可用，已回退到 SellerSprite keyword-miner 趋势序列。",
                    google_error,
                ),
            )
        except Exception as fallback_exc:
            return GoogleTrendSnapshot(
                keyword=keyword,
                geo=geo,
                trend_direction_90d=TrendDirection.UNKNOWN,
                trend_direction_12m=TrendDirection.UNKNOWN,
                seasonality_flag=False,
                trend_status=ValidationStatus.FAILED,
                trend_conflict_flag=False,
                result_link=result_link,
                source="google_trends",
                error_message=_compose_error_message(str(fallback_exc), google_error),
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch Google Trends directions for a keyword.")
    parser.add_argument("keyword", type=str, help="Keyword to query.")
    parser.add_argument("--geo", type=str, default="US", help="Google Trends geo code.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    client = GoogleTrendsClient()
    snapshot = client.fetch_keyword(args.keyword, geo=args.geo)
    print(json.dumps(snapshot.__dict__, ensure_ascii=False, indent=2, default=str))


def _fetch_timeseries(keyword: str, *, geo: str, time_range: str) -> list[int]:
    explore_req = {
        "comparisonItem": [{"keyword": keyword, "geo": geo, "time": time_range}],
        "category": 0,
        "property": "",
    }
    explore_url = (
        f"{BASE_URL}/api/explore?hl=en-US&tz=0&req={quote_plus(json.dumps(explore_req, ensure_ascii=False))}"
    )
    explore_data = _load_google_json(explore_url)
    widgets = explore_data.get("widgets") or []
    timeline_widget = next((widget for widget in widgets if widget.get("id") == "TIMESERIES"), None)
    if timeline_widget is None:
        raise RuntimeError("Google Trends explore response missing TIMESERIES widget")

    request_payload = timeline_widget.get("request")
    token = timeline_widget.get("token")
    if not request_payload or not token:
        raise RuntimeError("Google Trends TIMESERIES widget missing request/token")

    multiline_url = (
        f"{BASE_URL}/api/widgetdata/multiline?hl=en-US&tz=0"
        f"&req={quote_plus(json.dumps(request_payload, ensure_ascii=False))}"
        f"&token={quote_plus(str(token))}"
    )
    multiline_data = _load_google_json(multiline_url)
    timeline_rows = ((multiline_data.get("default") or {}).get("timelineData") or [])
    values: list[int] = []
    for row in timeline_rows:
        raw_values = row.get("value") or []
        if not raw_values:
            continue
        try:
            values.append(int(raw_values[0]))
        except Exception:
            continue
    if not values:
        raise RuntimeError("Google Trends returned no timeline values")
    return values


def _fetch_timeseries_browser(keyword: str, *, geo: str, time_range: str) -> list[int]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("缺少 playwright，无法启用 Google Trends 浏览器抓取 fallback。") from exc

    target_url = f"{BASE_URL}/explore?geo={geo}&date={quote_plus(time_range)}&q={quote_plus(keyword)}"
    captured: list[int] = []
    with sync_playwright() as playwright:  # pragma: no cover - external browser
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(user_agent=USER_AGENT, locale="en-US")

        def handle_response(response) -> None:
            if "/trends/api/widgetdata/multiline" not in response.url:
                return
            try:
                payload = response.text()
                if payload.startswith(")]}',"):
                    payload = payload[5:]
                data = json.loads(payload)
                values = _extract_timeline_values(data)
                if values:
                    captured[:] = values
            except Exception:
                return

        context.on("response", handle_response)
        try:
            page = context.new_page()
            page.goto(target_url, wait_until="domcontentloaded", timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            page.wait_for_timeout(6000)
        finally:
            context.close()
            browser.close()

    if not captured:
        raise RuntimeError("Google Trends 浏览器抓取未获取到 timelineData")
    return captured


def _load_google_json(url: str) -> dict:
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urlopen(request, timeout=30) as response:  # nosec B310
        payload = response.read().decode("utf-8", errors="ignore")
    if payload.startswith(")]}',"):
        payload = payload[5:]
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise RuntimeError("Google Trends returned invalid JSON payload")
    return data


def _extract_timeline_values(multiline_data: dict) -> list[int]:
    timeline_rows = ((multiline_data.get("default") or {}).get("timelineData") or [])
    values: list[int] = []
    for row in timeline_rows:
        raw_values = row.get("value") or []
        if not raw_values:
            continue
        try:
            values.append(int(raw_values[0]))
        except Exception:
            continue
    return values


def _classify_direction(values: list[int]) -> TrendDirection:
    if len(values) < 3:
        return TrendDirection.UNKNOWN
    bucket = max(1, len(values) // 3)
    start_avg = sum(values[:bucket]) / bucket
    end_avg = sum(values[-bucket:]) / bucket
    delta = end_avg - start_avg
    if delta >= 8:
        return TrendDirection.UP
    if delta <= -8:
        return TrendDirection.DOWN
    return TrendDirection.FLAT


def _detect_seasonality(values: list[int]) -> bool:
    if len(values) < 9:
        return False
    peak = max(values)
    trough = min(values)
    return (peak - trough) >= 35 and peak >= 70 and trough <= 35


def _slice_last(values: list[int], count: int) -> list[int]:
    if count <= 0:
        return []
    return values[-count:]


def _compose_error_message(primary: str, upstream: Optional[str]) -> str:
    if upstream:
        return f"{primary} 上游错误: {upstream}"
    return primary


if __name__ == "__main__":
    main()

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from src.integrations.config import IntegrationSettings, get_integration_settings
from src.integrations.seller_sprite_login import ensure_authenticated

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36"
)
KEYWORD_MINER_API = "https://www.sellersprite.com/v3/api/keyword-miner"
KEYWORD_MINER_LINK = "https://www.sellersprite.com/v3/keyword-miner/?q={keyword}&marketId=1&batch=0"


@dataclass(frozen=True)
class SellerSpriteKeywordTrendResult:
    keyword: str
    trends: list[int]
    result_link: str


class SellerSpriteKeywordTrendClient:
    def __init__(self, settings: Optional[IntegrationSettings] = None) -> None:
        self.settings = settings or get_integration_settings()

    def fetch_keyword(self, keyword: str) -> SellerSpriteKeywordTrendResult:
        try:
            return self._fetch_direct(keyword)
        except Exception:
            return self._fetch_browser(keyword)

    def _fetch_direct(self, keyword: str) -> SellerSpriteKeywordTrendResult:
        payload = {
            "keyword": keyword,
            "market": 1,
            "pageNum": 1,
            "pageSize": 50,
            "historyDate": "",
            "orderBy": 21,
            "desc": True,
            "filterRootWord": 0,
            "matchType": 0,
            "amazonChoice": False,
            "keywordBidMatchType": "exact",
        }
        headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "Accept": "application/json, text/plain, */*",
            "User-Agent": USER_AGENT,
        }
        cookie_header = _build_cookie_header(self.settings.seller_sprite_storage_state_path)
        if cookie_header:
            headers["Cookie"] = cookie_header
        request = Request(
            KEYWORD_MINER_API,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urlopen(request, timeout=30) as response:  # nosec B310
            data = json.loads(response.read().decode("utf-8", errors="ignore"))

        if data.get("code") != "OK":
            raise RuntimeError(f"SellerSprite keyword-miner returned code={data.get('code')}")

        items = ((data.get("data") or {}).get("items")) or []
        matched = _pick_keyword_item(keyword, items)
        if matched is None:
            raise RuntimeError("SellerSprite keyword-miner did not return a matching keyword row")

        trend_rows = matched.get("trends") or []
        values: list[int] = []
        if isinstance(trend_rows, list):
            for row in trend_rows:
                if not isinstance(row, dict):
                    continue
                search = row.get("search")
                try:
                    values.append(int(search))
                except Exception:
                    continue
        if not values:
            raise RuntimeError("SellerSprite keyword-miner returned no trend values")

        return SellerSpriteKeywordTrendResult(
            keyword=keyword,
            trends=values,
            result_link=KEYWORD_MINER_LINK.format(keyword=quote_plus(keyword)),
        )

    def _fetch_browser(self, keyword: str) -> SellerSpriteKeywordTrendResult:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError("缺少 playwright，无法执行 SellerSprite 趋势浏览器兜底。") from exc

        url = "https://www.sellersprite.com/v3/keyword-miner"
        captured_items: list[dict[str, Any]] = []
        with sync_playwright() as playwright:  # pragma: no cover - external browser
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.settings.seller_sprite_chrome_user_data_dir),
                executable_path=str(self.settings.seller_sprite_chrome_executable),
                headless=False,
                args=[f"--profile-directory={self.settings.seller_sprite_chrome_profile_name}"],
            )
            try:
                def handle_response(response) -> None:
                    if "/v3/api/keyword-miner" not in response.url:
                        return
                    try:
                        payload = response.json()
                    except Exception:
                        return
                    items = ((payload.get("data") or {}).get("items")) or []
                    if isinstance(items, list) and items:
                        captured_items[:] = items

                context.on("response", handle_response)
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=90000)
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                page.wait_for_timeout(5000)
                ensure_authenticated(page, self.settings, return_url=url)
                page.wait_for_timeout(3000)
                page.locator("input[placeholder*='输入关键词']").first.fill(keyword)
                page.locator("button:has-text('立即查询')").first.click()
                page.wait_for_timeout(12000)
            finally:
                context.close()

        matched = _pick_keyword_item(keyword, captured_items)
        if matched is None:
            raise RuntimeError("SellerSprite keyword-miner browser fallback did not return a matching keyword row")
        values = _extract_trend_values(matched)
        if not values:
            raise RuntimeError("SellerSprite keyword-miner browser fallback returned no trend values")
        return SellerSpriteKeywordTrendResult(
            keyword=keyword,
            trends=values,
            result_link=KEYWORD_MINER_LINK.format(keyword=quote_plus(keyword)),
        )


def _pick_keyword_item(keyword: str, items: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    target = keyword.strip().lower()
    exact = None
    first = None
    for item in items:
        if not isinstance(item, dict):
            continue
        if first is None:
            first = item
        current = str(item.get("keyword") or "").strip().lower()
        if current == target:
            exact = item
            break
    return exact or first


def _extract_trend_values(item: dict[str, Any]) -> list[int]:
    trend_rows = item.get("trends") or []
    values: list[int] = []
    if isinstance(trend_rows, list):
        for row in trend_rows:
            if not isinstance(row, dict):
                continue
            search = row.get("search")
            try:
                values.append(int(search))
            except Exception:
                continue
    return values


def _build_cookie_header(storage_state_path: Path) -> str:
    if not storage_state_path.exists():
        return ""
    try:
        payload = json.loads(storage_state_path.read_text(encoding="utf-8"))
    except Exception:
        return ""
    cookies = payload.get("cookies") or []
    pairs: list[str] = []
    for cookie in cookies:
        if not isinstance(cookie, dict):
            continue
        domain = str(cookie.get("domain") or "")
        if "sellersprite.com" not in domain:
            continue
        name = cookie.get("name")
        value = cookie.get("value")
        if not name or value is None:
            continue
        pairs.append(f"{name}={value}")
    return "; ".join(pairs)

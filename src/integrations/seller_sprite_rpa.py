from __future__ import annotations

import re
from decimal import Decimal
from datetime import date
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

from src.integrations.config import IntegrationSettings
from src.integrations.seller_sprite_login import ensure_authenticated
from src.integrations.seller_sprite_session import detect_session_state
from src.integrations.types import ScanCandidate, SellerSpriteValidationSnapshot


class SellerSpriteRPAValidator:
    def __init__(self, settings: IntegrationSettings) -> None:
        self.settings = settings

    def validate_candidate(self, candidate: ScanCandidate) -> SellerSpriteValidationSnapshot:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise RuntimeError(
                "SELLER_SPRITE_VALIDATION_MODE=browser_rpa 需要先安装 playwright："
                "python3 -m pip install --user playwright && python3 -m playwright install chromium"
            ) from exc

        url_template = self.settings.seller_sprite_product_url_template
        target_url = _build_target_url(candidate, url_template)
        body_text = ""
        with sync_playwright() as playwright:  # pragma: no cover - external browser
            browser, context = _open_context(playwright, self.settings)
            captured_lookup_payloads: list[dict[str, Any]] = []
            try:
                def handle_response(response) -> None:
                    if "/v3/api/competing-lookup" not in response.url:
                        return
                    try:
                        captured_lookup_payloads.append(response.json())
                    except Exception:
                        return

                context.on("response", handle_response)
                page = context.new_page()
                page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                try:
                    page.wait_for_load_state("networkidle", timeout=30000)
                except Exception:
                    pass
                ensure_authenticated(page, self.settings, return_url=target_url)
                if page.url != target_url:
                    page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=30000)
                    except Exception:
                        pass
                captured_lookup_payloads.clear()
                page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                try:
                    page.wait_for_load_state("networkidle", timeout=30000)
                except Exception:
                    pass
                page.wait_for_timeout(6000)
                body_text = page.locator("body").inner_text()
                session_state = detect_session_state(body_text)
                if session_state == "guest":
                    raise RuntimeError(
                        "SellerSprite 当前是游客态，无法稳定执行验证。请先重新执行专用 profile bootstrap。"
                    )
                self.settings.seller_sprite_storage_state_path.parent.mkdir(parents=True, exist_ok=True)
                context.storage_state(path=str(self.settings.seller_sprite_storage_state_path))
            finally:
                context.close()
                if browser is not None:
                    browser.close()

        snapshot = _extract_competitor_lookup_snapshot_from_payloads(candidate.asin, captured_lookup_payloads)
        if snapshot is None or _snapshot_is_empty(snapshot):
            with sync_playwright() as playwright:  # pragma: no cover - external browser
                browser, context = _open_context(playwright, self.settings)
                retry_payloads: list[dict[str, Any]] = []
                try:
                    def handle_retry_response(response) -> None:
                        if "/v3/api/competing-lookup" not in response.url:
                            return
                        try:
                            retry_payloads.append(response.json())
                        except Exception:
                            return

                    context.on("response", handle_retry_response)
                    page = context.new_page()
                    page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=30000)
                    except Exception:
                        pass
                    page.wait_for_timeout(9000)
                    body_text = page.locator("body").inner_text()
                finally:
                    context.close()
                    if browser is not None:
                        browser.close()
            snapshot = _extract_competitor_lookup_snapshot_from_payloads(candidate.asin, retry_payloads)

        if snapshot is None:
            if "搜索结果数" in body_text or "查竞品" in body_text:
                snapshot = SellerSpriteValidationSnapshot()
            else:
                snapshot = SellerSpriteValidationSnapshot(
                    monthly_sales=_extract_int(body_text, ["月销量", "Monthly Sales"]),
                    sales_growth=_extract_percent(body_text, ["销量增长率", "Sales Growth"]),
                    rating=_extract_decimal(body_text, ["评分", "Rating"]),
                    review_count=_extract_int(body_text, ["评论数", "Reviews", "Review Count"]),
                    days_on_market=_extract_int(body_text, ["上架天数", "Days on Market"]),
                    monthly_revenue=_extract_currency(body_text, ["月销售额", "Monthly Revenue"]),
                    size_tier=_extract_text(body_text, ["包装尺寸分段", "Size Tier"]),
                    fba_fee=_extract_currency(body_text, ["FBA", "FBA费用"]),
                    category_path=_extract_text(body_text, ["类目路径", "Category Path"]),
                    primary_keyword=_extract_text(body_text, ["主关键词", "Primary Keyword"]),
                    product_concentration_top12=_extract_percent(body_text, ["商品前12集中度", "Top 12 Concentration"]),
                    search_volume=_extract_int(body_text, ["搜索量", "Search Volume"]),
                )
        return _merge_lookup_snapshot(snapshot, body_text)


def _extract_text(text: str, labels: list[str]) -> Optional[str]:
    for label in labels:
        pattern = re.compile(rf"{re.escape(label)}\s*[:：]?\s*([^\n]+)")
        match = pattern.search(text)
        if match:
            return match.group(1).strip()
    return None


def _extract_int(text: str, labels: list[str]) -> Optional[int]:
    raw = _extract_text(text, labels)
    if not raw:
        return None
    digits = re.sub(r"[^\d]", "", raw)
    return int(digits) if digits else None


def _extract_decimal(text: str, labels: list[str]) -> Optional[Decimal]:
    raw = _extract_text(text, labels)
    if not raw:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", raw)
    return Decimal(match.group(1)) if match else None


def _extract_percent(text: str, labels: list[str]) -> Optional[Decimal]:
    raw = _extract_text(text, labels)
    if not raw:
        return None
    match = re.search(r"(-?\d+(?:\.\d+)?)\s*%", raw)
    if match:
        return Decimal(match.group(1)) / Decimal("100")
    match = re.search(r"(-?\d+(?:\.\d+)?)", raw)
    return Decimal(match.group(1)) if match else None


def _extract_currency(text: str, labels: list[str]) -> Optional[Decimal]:
    raw = _extract_text(text, labels)
    if not raw:
        return None
    match = re.search(r"(\d+(?:\.\d+)?)", raw.replace(",", ""))
    return Decimal(match.group(1)) if match else None


def available_chrome_profiles(user_data_dir: Path) -> list[str]:
    if not user_data_dir.exists():
        return []
    return sorted(
        path.name
        for path in user_data_dir.iterdir()
        if path.is_dir() and (path.name == "Default" or path.name.startswith("Profile "))
    )


def _build_target_url(candidate: ScanCandidate, url_template: Optional[str]) -> str:
    if url_template:
        return url_template.format(asin=candidate.asin, keyword=quote(candidate.title))
    return (
        "https://www.sellersprite.com/v3/competitor-lookup"
        f"?market=US&monthName=bsr_sales_nearly&asins=%5B%22{candidate.asin}%22%5D"
        "&page=1&nodeIdPaths=%5B%5D&symbolFlag=true&size=60"
        "&order%5Bfield%5D=amz_unit&order%5Bdesc%5D=true&lowPrice=N"
    )


def _merge_lookup_snapshot(
    snapshot: SellerSpriteValidationSnapshot,
    body_text: str,
) -> SellerSpriteValidationSnapshot:
    lookup = _extract_competitor_lookup_snapshot(body_text)
    if lookup is None:
        return snapshot
    return SellerSpriteValidationSnapshot(
        monthly_sales=snapshot.monthly_sales or lookup.monthly_sales,
        sales_growth=snapshot.sales_growth or lookup.sales_growth,
        rating=snapshot.rating or lookup.rating,
        review_count=snapshot.review_count or lookup.review_count,
        days_on_market=snapshot.days_on_market or lookup.days_on_market,
        monthly_revenue=snapshot.monthly_revenue or lookup.monthly_revenue,
        size_tier=snapshot.size_tier or lookup.size_tier,
        fba_fee=snapshot.fba_fee or lookup.fba_fee,
        category_path=snapshot.category_path or lookup.category_path,
        primary_keyword=snapshot.primary_keyword or lookup.primary_keyword,
        product_concentration_top12=snapshot.product_concentration_top12 or lookup.product_concentration_top12,
        search_volume=snapshot.search_volume or lookup.search_volume,
    )


def _extract_competitor_lookup_snapshot(body_text: str) -> Optional[SellerSpriteValidationSnapshot]:
    normalized = " ".join(body_text.split())
    if "搜索结果数:" not in normalized:
        return None
    result_count_match = re.search(r"搜索结果数:\s*(\d+)", normalized)
    if result_count_match and int(result_count_match.group(1)) == 0:
        return None
    if "暂无结果" in normalized:
        return None

    sales_match = re.search(
        r"品牌:[^\s]+?\s+\d[\d,]*\s+-?\d[\d,]*\s+-?\d+(?:\.\d+)?%\s+(\d[\d,]*)\s+(-?\d+(?:\.\d+)?)%\s+\$([\d,]+(?:\.\d+)?)",
        normalized,
    )
    tail_match = re.search(
        r"(\d[\d,]*)\s+(\d[\d,]*)\s+(\d[\d,]*)\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)%\s+\$(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)%\s+(\d{4}-\d{2}-\d{2})",
        normalized,
    )
    category_match = re.search(r"浏览同类目:\s*(.*?)\s*中文类目名:", normalized)
    size_match = re.search(r"包装尺寸:\s.*?\((.*?)\)", normalized)

    monthly_sales = int(sales_match.group(1).replace(",", "")) if sales_match else None
    sales_growth = Decimal(sales_match.group(2)) / Decimal("100") if sales_match else None
    monthly_revenue = Decimal(sales_match.group(3).replace(",", "")) if sales_match else None
    review_count = int(tail_match.group(2).replace(",", "")) if tail_match else None
    rating = Decimal(tail_match.group(4)) if tail_match else None
    fba_fee = Decimal(tail_match.group(6)) if tail_match else None
    launch_date = date.fromisoformat(tail_match.group(8)) if tail_match else None
    days_on_market = (date.today() - launch_date).days if launch_date else None

    if all(
        value is None
        for value in (monthly_sales, sales_growth, monthly_revenue, review_count, rating, fba_fee, days_on_market)
    ):
        return None

    return SellerSpriteValidationSnapshot(
        monthly_sales=monthly_sales,
        sales_growth=sales_growth,
        rating=rating,
        review_count=review_count,
        days_on_market=days_on_market,
        monthly_revenue=monthly_revenue,
        size_tier=size_match.group(1).strip() if size_match else None,
        fba_fee=fba_fee,
        category_path=category_match.group(1).strip() if category_match else None,
    )


def _extract_competitor_lookup_snapshot_from_payloads(
    asin: str,
    payloads: list[dict[str, Any]],
) -> Optional[SellerSpriteValidationSnapshot]:
    target = asin.strip().upper()
    matched_item: Optional[dict[str, Any]] = None
    for payload in reversed(payloads):
        items = (((payload.get("data") or {}).get("items")) or [])
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            if str(item.get("asin") or "").strip().upper() == target:
                matched_item = item
                break
        if matched_item is not None:
            break

    if matched_item is None:
        return None

    price = _decimal_or_none(matched_item.get("price"))
    monthly_sales = _int_or_none(matched_item.get("amzUnit")) or _int_or_none(matched_item.get("estimatedSales"))
    monthly_revenue = (
        _decimal_or_none(matched_item.get("subTotalAmount"))
        or _decimal_or_none(matched_item.get("totalAmount"))
    )
    if monthly_revenue is None and price is not None and monthly_sales is not None:
        monthly_revenue = price * Decimal(monthly_sales)

    return SellerSpriteValidationSnapshot(
        monthly_sales=monthly_sales,
        sales_growth=_derive_sales_growth_from_item(matched_item),
        rating=_decimal_or_none(matched_item.get("rating")),
        review_count=_int_or_none(matched_item.get("reviews")),
        days_on_market=_int_or_none(matched_item.get("availableDays")),
        monthly_revenue=monthly_revenue,
        size_tier=_map_size_tier(matched_item.get("pkgDimensionType") or matched_item.get("dimensionType")),
        fba_fee=_decimal_or_none(matched_item.get("fba")),
        category_path=_normalize_text(matched_item.get("nodeLabelPathLocale") or matched_item.get("nodeLabelPath")),
        primary_keyword=None,
        product_concentration_top12=None,
        search_volume=None,
    )


def _snapshot_is_empty(snapshot: SellerSpriteValidationSnapshot) -> bool:
    return all(
        value is None
        for value in (
            snapshot.monthly_sales,
            snapshot.sales_growth,
            snapshot.rating,
            snapshot.review_count,
            snapshot.days_on_market,
            snapshot.monthly_revenue,
            snapshot.size_tier,
            snapshot.fba_fee,
            snapshot.category_path,
            snapshot.primary_keyword,
            snapshot.product_concentration_top12,
            snapshot.search_volume,
        )
    )


def _derive_sales_growth_from_item(item: dict[str, Any]) -> Optional[Decimal]:
    trend_rows = item.get("amzUnitTrends") or []
    normalized_rows: list[tuple[str, Decimal]] = []
    if isinstance(trend_rows, list):
        for row in trend_rows:
            if not isinstance(row, dict):
                continue
            key = str(row.get("dk") or "").strip()
            sales = _decimal_or_none(row.get("sales"))
            if not key or sales is None:
                continue
            normalized_rows.append((key, sales))
    normalized_rows.sort(key=lambda pair: pair[0])
    if len(normalized_rows) >= 2:
        previous = normalized_rows[-2][1]
        current = normalized_rows[-1][1]
        if previous > 0:
            return (current - previous) / previous

    total_units_growth = _decimal_or_none(item.get("totalUnitsGrowth"))
    if total_units_growth is not None:
        return total_units_growth / Decimal("100")
    return None


def _normalize_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).replace("\n", " / ").strip()
    return text or None


def _decimal_or_none(value: Any) -> Optional[Decimal]:
    if value in {None, ""}:
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _int_or_none(value: Any) -> Optional[int]:
    if value in {None, ""}:
        return None
    try:
        return int(Decimal(str(value)))
    except Exception:
        return None


def _map_size_tier(value: Any) -> Optional[str]:
    code = _normalize_text(value)
    if not code:
        return None
    size_labels = {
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
    return size_labels.get(code, code)


def _open_context(playwright, settings: IntegrationSettings):
    storage_state_path = settings.seller_sprite_storage_state_path
    if not settings.seller_sprite_headless:
        chrome_user_data_dir = settings.seller_sprite_chrome_user_data_dir
        chrome_executable = settings.seller_sprite_chrome_executable
        if chrome_user_data_dir is None:
            raise RuntimeError("缺少 SELLER_SPRITE_CHROME_USER_DATA_DIR 配置。")
        if chrome_executable is None:
            raise RuntimeError("缺少 SELLER_SPRITE_CHROME_EXECUTABLE 配置。")
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(chrome_user_data_dir),
            executable_path=str(chrome_executable),
            headless=False,
            args=[f"--profile-directory={settings.seller_sprite_chrome_profile_name}"],
        )
        return None, context

    if storage_state_path.exists():
        browser = playwright.chromium.launch(headless=settings.seller_sprite_headless)
        context = browser.new_context(storage_state=str(storage_state_path))
        return browser, context

    if settings.seller_sprite_headless:
        raise RuntimeError(
            "当前没有可用的 SellerSprite storage_state，且 macOS 下持久 Chrome profile 的 headless 模式不稳定。"
            "请先执行 bootstrap 生成登录态。"
        )
    raise RuntimeError("缺少 SellerSprite 登录态。")

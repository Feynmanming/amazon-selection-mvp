from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from src.integrations.config import get_integration_settings
from src.integrations.seller_sprite_login import ensure_authenticated


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CAPTURE_DIR = PROJECT_ROOT / "data" / "seller_sprite" / "captures"
PRODUCT_RESEARCH_URL = "https://www.sellersprite.com/v3/product-research"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture SellerSprite product-research API traffic.")
    parser.add_argument("--profile", type=str, default="", help="Chrome profile name. Defaults to configured profile.")
    parser.add_argument("--headless", action="store_true", help="Run with storage_state in headless mode.")
    parser.add_argument(
        "--use-profile",
        action="store_true",
        help="Force persistent Chrome profile instead of storage_state.",
    )
    parser.add_argument("--wait-ms", type=int, default=5000, help="Extra wait after loading in milliseconds.")
    parser.add_argument(
        "--click-search",
        action="store_true",
        help="Click the product-research search button to trigger result requests.",
    )
    return parser.parse_args()


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("缺少 playwright。先执行：python3 -m pip install --user playwright") from exc

    args = parse_args()
    settings = get_integration_settings()
    captured, output_dir = capture_product_research(
        settings=settings,
        profile=args.profile,
        headless=args.headless,
        use_profile=args.use_profile,
        wait_ms=args.wait_ms,
        click_search=args.click_search,
        save_artifacts=True,
    )

    print(f"Saved product-research capture: {output_dir}")
    print(f"Captured endpoints: {sorted(captured.keys())}")


def capture_product_research(
    *,
    settings,
    profile: str = "",
    headless: bool = False,
    use_profile: bool = False,
    wait_ms: int = 5000,
    click_search: bool = True,
    recommendation_mode: str | None = None,
    save_artifacts: bool = True,
) -> tuple[dict[str, dict[str, Any]], Path]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("缺少 playwright。先执行：python3 -m pip install --user playwright") from exc

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = CAPTURE_DIR / f"{timestamp}_product_research"
    output_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:  # pragma: no cover - external browser
        browser, context = _open_context(
            playwright,
            settings,
            headless=headless,
            profile=profile,
            use_profile=use_profile,
        )
        captured: dict[str, dict[str, Any]] = {}

        def handle_response(response) -> None:
            url = response.url
            if "/v3/api/product-research" not in url:
                return
            key = _capture_key(url)
            request = response.request
            entry = {
                "url": url,
                "method": request.method,
                "resource_type": request.resource_type,
                "status": response.status,
                "headers": dict(request.headers),
                "post_data": request.post_data,
            }
            try:
                content_type = (response.headers.get("content-type") or "").lower()
                if "application/json" in content_type:
                    entry["json"] = response.json()
                else:
                    entry["text"] = response.text()[:10000]
            except Exception as exc:  # pragma: no cover - best effort capture
                entry["capture_error"] = str(exc)
            captured[key] = entry

        context.on("response", handle_response)
        try:
            page = context.new_page()
            page.goto(PRODUCT_RESEARCH_URL, wait_until="domcontentloaded", timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            if wait_ms > 0:
                page.wait_for_timeout(wait_ms)
            ensure_authenticated(page, settings, return_url=PRODUCT_RESEARCH_URL)
            if page.url != PRODUCT_RESEARCH_URL:
                page.goto(PRODUCT_RESEARCH_URL, wait_until="domcontentloaded", timeout=90000)
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                if wait_ms > 0:
                    page.wait_for_timeout(wait_ms)

            if recommendation_mode:
                _select_recommendation_mode(page, recommendation_mode)
                page.wait_for_timeout(max(wait_ms, 1500))

            if click_search:
                _click_search(page)
                page.wait_for_timeout(max(wait_ms, 3000))

            title = page.title()
            current_url = page.url
            body_text = page.locator("body").inner_text()

            if save_artifacts:
                page.screenshot(path=str(output_dir / "page.png"), full_page=True)
                (output_dir / "body.txt").write_text(body_text, encoding="utf-8")
                (output_dir / "page.html").write_text(page.content(), encoding="utf-8")
                (output_dir / "captures.json").write_text(
                    json.dumps(captured, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                (output_dir / "summary.json").write_text(
                    json.dumps(
                        {
                            "captured_at": datetime.now().isoformat(timespec="seconds"),
                            "title": title,
                            "current_url": current_url,
                            "capture_keys": sorted(captured.keys()),
                            "output_dir": str(output_dir),
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
        finally:
            context.close()
            if browser is not None:
                browser.close()

    return captured, output_dir


def _open_context(playwright, settings, *, headless: bool, profile: str, use_profile: bool):
    storage_state_path = settings.seller_sprite_storage_state_path
    if storage_state_path.exists() and not use_profile:
        browser = playwright.chromium.launch(headless=headless)
        context = browser.new_context(storage_state=str(storage_state_path))
        return browser, context

    executable = settings.seller_sprite_chrome_executable
    user_data_dir = settings.seller_sprite_chrome_user_data_dir
    if executable is None or user_data_dir is None:
        raise SystemExit("缺少 SellerSprite Chrome 运行配置。")
    if headless:
        raise SystemExit("当前无 storage_state，不能使用 headless。先执行 bootstrap。")

    context = playwright.chromium.launch_persistent_context(
        user_data_dir=str(user_data_dir),
        executable_path=str(executable),
        headless=False,
        args=[f"--profile-directory={profile or settings.seller_sprite_chrome_profile_name}"],
    )
    return None, context


def _click_search(page) -> None:
    selectors = [
        "button:has-text('开始筛选')",
        "button:has-text('立即筛选')",
        "button:has-text('筛选')",
    ]
    for selector in selectors:
        locator = page.locator(selector)
        if locator.count() > 0:
            locator.first.click()
            return
    raise RuntimeError("未找到 product-research 页面上的筛选按钮。")


def _select_recommendation_mode(page, recommendation_mode: str) -> None:
    selectors = [
        f"button:has-text('{recommendation_mode}')",
        f"a:has-text('{recommendation_mode}')",
    ]
    for selector in selectors:
        locator = page.locator(selector)
        for index in range(locator.count()):
            candidate = locator.nth(index)
            try:
                if not candidate.is_visible():
                    continue
                candidate.click()
                return
            except Exception:
                continue
    raise RuntimeError(f"未找到推荐模式按钮：{recommendation_mode}")


def _capture_key(url: str) -> str:
    if url.endswith("/init"):
        return "product_research_init"
    return "product_research_search"


if __name__ == "__main__":
    main()

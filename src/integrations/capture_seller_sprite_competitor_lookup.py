from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.integrations.config import get_integration_settings
from src.integrations.seller_sprite_login import ensure_authenticated


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CAPTURE_DIR = PROJECT_ROOT / "data" / "seller_sprite" / "captures"
COMPETITOR_LOOKUP_URL = "https://www.sellersprite.com/v3/competitor-lookup"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture SellerSprite competitor-lookup API traffic.")
    parser.add_argument("asin", type=str, help="ASIN to query.")
    parser.add_argument("--profile", type=str, default="", help="Chrome profile name. Defaults to configured profile.")
    parser.add_argument("--wait-ms", type=int, default=8000, help="Extra wait after loading in milliseconds.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_integration_settings()
    captured, output_dir = capture_competitor_lookup(
        asin=args.asin.strip().upper(),
        settings=settings,
        profile=args.profile,
        wait_ms=args.wait_ms,
        save_artifacts=True,
    )
    print(f"Saved competitor-lookup capture: {output_dir}")
    print(f"Captured endpoints: {sorted(captured.keys())}")


def capture_competitor_lookup(
    *,
    asin: str,
    settings,
    profile: str = "",
    wait_ms: int = 8000,
    save_artifacts: bool = True,
) -> tuple[dict[str, dict[str, Any]], Path]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("缺少 playwright。先执行：python3 -m pip install --user playwright") from exc

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = CAPTURE_DIR / f"{timestamp}_competitor_lookup_{asin}"
    output_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:  # pragma: no cover - external browser
        executable = settings.seller_sprite_chrome_executable
        user_data_dir = settings.seller_sprite_chrome_user_data_dir
        if executable is None or user_data_dir is None:
            raise RuntimeError("缺少 SellerSprite Chrome 运行配置。")

        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            executable_path=str(executable),
            headless=False,
            args=[f"--profile-directory={profile or settings.seller_sprite_chrome_profile_name}"],
        )
        captured: dict[str, dict[str, Any]] = {}

        def handle_response(response) -> None:
            url = response.url
            if "/v3/api/" not in url:
                return
            key = _capture_key(url, len(captured) + 1)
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
                    entry["text"] = response.text()[:15000]
            except Exception as exc:  # pragma: no cover - best effort capture
                entry["capture_error"] = str(exc)
            captured[key] = entry

        context.on("response", handle_response)
        try:
            page = context.new_page()
            page.goto(COMPETITOR_LOOKUP_URL, wait_until="domcontentloaded", timeout=90000)
            _wait_network_idle(page)
            page.wait_for_timeout(wait_ms)
            ensure_authenticated(page, settings, return_url=COMPETITOR_LOOKUP_URL)
            if page.url != COMPETITOR_LOOKUP_URL:
                page.goto(COMPETITOR_LOOKUP_URL, wait_until="domcontentloaded", timeout=90000)
                _wait_network_idle(page)
                page.wait_for_timeout(wait_ms)

            _fill_asin(page, asin)
            _click_query(page)
            page.wait_for_timeout(max(wait_ms, 5000))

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
                            "asin": asin,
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

    return captured, output_dir


def _wait_network_idle(page) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass


def _fill_asin(page, asin: str) -> None:
    selector = "input[placeholder*='ASIN'], input[placeholder*='产品链接'], textarea[placeholder*='ASIN']"
    locator = page.locator(selector)
    if locator.count() <= 0:
        raise RuntimeError("未找到 competitor-lookup 的 ASIN 输入框。")
    target = locator.first
    page.evaluate(
        """
        ({ selector, value }) => {
          const el = document.querySelector(selector);
          if (!el) return false;
          el.removeAttribute('disabled');
          el.value = value;
          ['input', 'change', 'blur'].forEach((name) => {
            el.dispatchEvent(new Event(name, { bubbles: true }));
          });
          return true;
        }
        """,
        {"selector": selector.split(",")[0], "value": asin},
    )
    try:
        target.fill(asin, timeout=3000)
    except Exception:
        pass


def _click_query(page) -> None:
    selectors = [
        "button:has-text('立即查询')",
        "button:has-text('查询')",
    ]
    for selector in selectors:
        locator = page.locator(selector)
        if locator.count() <= 0:
            continue
        locator.first.click()
        return
    raise RuntimeError("未找到 competitor-lookup 页面上的查询按钮。")


def _capture_key(url: str, index: int) -> str:
    tail = url.split("/v3/api/")[-1].split("?")[0].strip("/") or "unknown"
    return f"{index:03d}_{tail.replace('/', '_')}"


if __name__ == "__main__":
    main()

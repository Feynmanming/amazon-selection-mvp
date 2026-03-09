from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.integrations.config import get_integration_settings
from src.integrations.seller_sprite_login import ensure_authenticated
from src.integrations.seller_sprite_session import detect_session_state


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROBE_DIR = PROJECT_ROOT / "data" / "seller_sprite" / "probes"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Probe SellerSprite pages with the dedicated automation profile.")
    parser.add_argument("--url", type=str, default="", help="Optional target URL. Defaults to SELLER_SPRITE_START_URL.")
    parser.add_argument("--profile", type=str, default="", help="Chrome profile name. Defaults to configured profile.")
    parser.add_argument("--headless", action="store_true", help="Run headless for non-interactive probing.")
    parser.add_argument(
        "--wait-ms",
        type=int,
        default=5000,
        help="Additional wait after navigation in milliseconds.",
    )
    parser.add_argument(
        "--dump-links",
        action="store_true",
        help="Capture anchor text/href pairs from the page.",
    )
    return parser.parse_args()


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("缺少 playwright。先执行：python3 -m pip install --user playwright") from exc

    args = parse_args()
    settings = get_integration_settings()
    executable = settings.seller_sprite_chrome_executable
    user_data_dir = settings.seller_sprite_chrome_user_data_dir
    if executable is None:
        raise SystemExit("未找到 Google Chrome 可执行文件。")
    if user_data_dir is None:
        raise SystemExit("缺少 SELLER_SPRITE_CHROME_USER_DATA_DIR。")

    profile_name = args.profile or settings.seller_sprite_chrome_profile_name
    target_url = args.url or settings.seller_sprite_start_url
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _slugify(target_url)
    output_dir = PROBE_DIR / f"{timestamp}_{slug}"
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Probing SellerSprite page: {target_url}")
    print(f"Output directory: {output_dir}")

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            executable_path=str(executable),
            headless=args.headless,
            args=[f"--profile-directory={profile_name}"],
        )
        try:
            page = context.new_page()
            page.goto(target_url, wait_until="domcontentloaded", timeout=90000)
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            if args.wait_ms > 0:
                page.wait_for_timeout(args.wait_ms)
            ensure_authenticated(page, settings, return_url=target_url)
            if page.url != target_url:
                page.goto(target_url, wait_until="domcontentloaded", timeout=90000)
                try:
                    page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass

            title = page.title()
            current_url = page.url
            body_text = page.locator("body").inner_text()
            html = page.content()
            anchors = _capture_anchors(page) if args.dump_links else []
            session_state = detect_session_state(body_text)
            if session_state != "guest":
                settings.seller_sprite_storage_state_path.parent.mkdir(parents=True, exist_ok=True)
                context.storage_state(path=str(settings.seller_sprite_storage_state_path))

            screenshot_path = output_dir / "page.png"
            html_path = output_dir / "page.html"
            text_path = output_dir / "body.txt"
            json_path = output_dir / "probe.json"

            page.screenshot(path=str(screenshot_path), full_page=True)
            html_path.write_text(html, encoding="utf-8")
            text_path.write_text(body_text, encoding="utf-8")
            json_path.write_text(
                json.dumps(
                    {
                        "captured_at": datetime.now().isoformat(timespec="seconds"),
                        "title": title,
                        "requested_url": target_url,
                        "current_url": current_url,
                        "profile_name": profile_name,
                        "chrome_user_data_dir": str(user_data_dir),
                        "storage_state_path": str(settings.seller_sprite_storage_state_path),
                        "session_state": session_state,
                        "screenshot_path": str(screenshot_path),
                        "html_path": str(html_path),
                        "text_path": str(text_path),
                        "anchors": anchors,
                        "detected_labels": _detect_labels(body_text),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        finally:
            context.close()

    print(f"Current URL: {current_url}")
    print(f"Title: {title}")
    print(f"Session state: {session_state}")
    print(f"Saved probe: {json_path}")


def _slugify(url: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", url).strip("-").lower()
    return cleaned[:80] or "page"


def _capture_anchors(page) -> list[dict[str, Any]]:
    anchor_rows = page.locator("a").evaluate_all(
        """
        (nodes) => nodes.slice(0, 300).map((node) => ({
          text: (node.innerText || '').trim(),
          href: node.href || '',
          title: node.title || ''
        }))
        """
    )
    normalized: list[dict[str, Any]] = []
    for row in anchor_rows:
        href = str(row.get("href") or "").strip()
        text = str(row.get("text") or "").strip()
        title = str(row.get("title") or "").strip()
        if not href and not text:
            continue
        normalized.append({"text": text[:200], "href": href[:500], "title": title[:200]})
    return normalized


def _detect_labels(body_text: str) -> dict[str, bool]:
    checks = {
        "monthly_sales": ["月销量", "Monthly Sales"],
        "sales_growth": ["销量增长率", "Sales Growth"],
        "search_volume": ["搜索量", "Search Volume"],
        "rating": ["评分", "Rating"],
        "review_count": ["评论数", "Reviews", "Review Count"],
        "days_on_market": ["上架天数", "Days on Market"],
        "fba_fee": ["FBA", "FBA费用"],
        "category_path": ["类目路径", "Category Path"],
        "primary_keyword": ["主关键词", "Primary Keyword"],
    }
    haystack = body_text.lower()
    return {
        key: any(label.lower() in haystack for label in labels)
        for key, labels in checks.items()
    }


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.integrations.config import get_integration_settings
from src.integrations.seller_sprite_rpa import available_chrome_profiles


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CALIBRATION_DIR = PROJECT_ROOT / "data" / "seller_sprite"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calibrate SellerSprite Chrome profile and URL template")
    parser.add_argument("--asin", type=str, default="", help="ASIN visible in the page URL, used to derive a template.")
    parser.add_argument("--profile", type=str, default="", help="Chrome profile name, e.g. Default or Profile 1.")
    parser.add_argument("--start-url", type=str, default="", help="Optional URL to open first.")
    return parser.parse_args()


def main() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "缺少 playwright。先执行：python3 -m pip install --user playwright"
        ) from exc

    args = parse_args()
    settings = get_integration_settings()
    user_data_dir = settings.seller_sprite_chrome_user_data_dir
    executable = settings.seller_sprite_chrome_executable
    if user_data_dir is None:
        raise SystemExit("缺少 SELLER_SPRITE_CHROME_USER_DATA_DIR。")
    if executable is None:
        raise SystemExit("未找到 Google Chrome 可执行文件。")

    profile_name = args.profile or settings.seller_sprite_chrome_profile_name
    profiles = available_chrome_profiles(user_data_dir)
    if profiles:
        print("Detected Chrome profiles:", ", ".join(profiles))
    print(f"Using profile: {profile_name}")
    print("Browser will open with your existing Chrome profile.")
    print("Please navigate to a SellerSprite product detail page, then return to this terminal and press Enter.")

    start_url = args.start_url or settings.seller_sprite_start_url
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            executable_path=str(executable),
            headless=False,
            args=[f"--profile-directory={profile_name}"],
        )
        try:
            page = context.new_page()
            page.goto(start_url, wait_until="domcontentloaded", timeout=60000)
            page.bring_to_front()
            _activate_chrome()
            input("Ready? Press Enter after SellerSprite page is fully visible... ")
            current_url = page.url
            body_text = page.locator("body").inner_text()
            html_text = page.content()
            calibration = build_calibration_result(
                current_url=current_url,
                body_text=body_text,
                html_text=html_text,
                asin=args.asin.strip().upper() or _extract_asin(current_url) or _extract_asin(body_text),
                profile_name=profile_name,
                user_data_dir=user_data_dir,
                chrome_executable=executable,
            )
            write_calibration_files(calibration, page)
        finally:
            context.close()

    print("Calibration saved.")
    print(f"Suggested SELLER_SPRITE_PRODUCT_URL_TEMPLATE={calibration['url_template'] or '[not detected]'}")
    print(f"Suggested SELLER_SPRITE_CHROME_PROFILE_NAME={profile_name}")


def build_calibration_result(
    *,
    current_url: str,
    body_text: str,
    html_text: str,
    asin: Optional[str],
    profile_name: str,
    user_data_dir: Path,
    chrome_executable: Path,
) -> dict[str, object]:
    labels = {
        "monthly_sales_found": _contains_any(body_text, ["月销量", "Monthly Sales"]),
        "sales_growth_found": _contains_any(body_text, ["销量增长率", "Sales Growth"]),
        "rating_found": _contains_any(body_text, ["评分", "Rating"]),
        "review_count_found": _contains_any(body_text, ["评论数", "Review Count", "Reviews"]),
        "search_volume_found": _contains_any(body_text, ["搜索量", "Search Volume"]),
    }
    return {
        "captured_at": datetime.now().isoformat(timespec="seconds"),
        "current_url": current_url,
        "asin": asin,
        "url_template": _derive_url_template(current_url, asin),
        "profile_name": profile_name,
        "chrome_user_data_dir": str(user_data_dir),
        "chrome_executable": str(chrome_executable),
        "field_detection": labels,
        "body_text_excerpt": body_text[:5000],
        "html_excerpt": html_text[:20000],
    }


def write_calibration_files(calibration: dict[str, object], page) -> None:
    CALIBRATION_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = CALIBRATION_DIR / f"calibration_{timestamp}.json"
    env_path = CALIBRATION_DIR / "seller_sprite.env"
    screenshot_path = CALIBRATION_DIR / f"calibration_{timestamp}.png"

    page.screenshot(path=str(screenshot_path), full_page=True)
    json_path.write_text(json.dumps(calibration, ensure_ascii=False, indent=2), encoding="utf-8")

    env_lines = [
        f"SELLER_SPRITE_CHROME_USER_DATA_DIR={calibration['chrome_user_data_dir']}",
        f"SELLER_SPRITE_CHROME_PROFILE_NAME={calibration['profile_name']}",
        f"SELLER_SPRITE_CHROME_EXECUTABLE={calibration['chrome_executable']}",
    ]
    if calibration.get("url_template"):
        env_lines.append(f"SELLER_SPRITE_PRODUCT_URL_TEMPLATE={calibration['url_template']}")
    env_path.write_text("\n".join(env_lines) + "\n", encoding="utf-8")


def _derive_url_template(url: str, asin: Optional[str]) -> Optional[str]:
    if not asin:
        return None
    if asin not in url:
        return None
    return url.replace(asin, "{asin}")


def _contains_any(text: str, labels: list[str]) -> bool:
    haystack = text.lower()
    return any(label.lower() in haystack for label in labels)


def _extract_asin(text: str) -> Optional[str]:
    match = re.search(r"\b(B0[A-Z0-9]{8})\b", text.upper())
    return match.group(1) if match else None


def _activate_chrome() -> None:
    subprocess.run(
        ["osascript", "-e", 'tell application "Google Chrome" to activate'],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    main()

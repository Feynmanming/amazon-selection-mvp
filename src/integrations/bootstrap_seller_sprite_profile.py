from __future__ import annotations

import argparse
from pathlib import Path

from src.integrations.config import get_integration_settings
from src.integrations.seller_sprite_login import ensure_authenticated
from src.integrations.seller_sprite_session import detect_session_state


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bootstrap dedicated SellerSprite automation Chrome profile")
    parser.add_argument("--profile", type=str, default="Default", help="Profile directory inside the automation user data dir.")
    parser.add_argument("--url", type=str, default="", help="Optional URL to open first.")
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
    executable = settings.seller_sprite_chrome_executable
    user_data_dir = settings.seller_sprite_chrome_user_data_dir
    storage_state_path = settings.seller_sprite_storage_state_path
    if executable is None:
        raise SystemExit("未找到 Google Chrome 可执行文件。")
    if user_data_dir is None:
        raise SystemExit("缺少 SELLER_SPRITE_CHROME_USER_DATA_DIR。")

    user_data_dir.mkdir(parents=True, exist_ok=True)
    storage_state_path.parent.mkdir(parents=True, exist_ok=True)
    start_url = args.url or settings.seller_sprite_start_url

    print(f"Automation user data dir: {user_data_dir}")
    print(f"Storage state path: {storage_state_path}")
    print(f"Chrome executable: {executable}")
    print(f"Opening Chrome with dedicated automation profile: {args.profile}")
    print("Please ensure SellerSprite is fully logged in in this browser. After login succeeds, return here and press Enter.")

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            executable_path=str(executable),
            headless=False,
            args=[f"--profile-directory={args.profile}"],
        )
        try:
            page = context.new_page()
            page.goto(start_url, wait_until="domcontentloaded", timeout=60000)
            page.bring_to_front()
            input("Ready? Press Enter after login is complete... ")
            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            session_state = ensure_authenticated(page, settings, return_url=start_url)
            body_text = page.locator("body").inner_text()
            if session_state == "unknown":
                session_state = detect_session_state(body_text)
            context.storage_state(path=str(storage_state_path))
            print(f"Current URL: {page.url}")
            print(f"Detected session state: {session_state}")
            print(f"Saved storage state: {storage_state_path}")
            if session_state == "guest":
                raise SystemExit("当前仍然是游客态。请在打开的浏览器里确认登录成功后，再重新执行 bootstrap。")
        finally:
            context.close()

    print("Dedicated automation profile is ready.")


if __name__ == "__main__":
    main()

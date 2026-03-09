from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.db.seed import DEFAULT_SHEET, DEFAULT_WORKBOOK
from src.integrations.seller_sprite_session import DEFAULT_STORAGE_STATE_PATH

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_AUTOMATION_CHROME_DIR = PROJECT_ROOT / "data" / "chrome_profiles" / "seller_sprite"
PROJECT_ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_AMAZON_NEW_RELEASES_URLS = [
    "https://www.amazon.com/gp/new-releases/pet-supplies",
    "https://www.amazon.com/gp/new-releases/home-garden",
    "https://www.amazon.com/gp/new-releases/sports-and-outdoors",
    "https://www.amazon.com/gp/new-releases/automotive",
    "https://www.amazon.com/gp/new-releases/beauty",
]


@dataclass(frozen=True)
class IntegrationSettings:
    scan_pipeline_mode: str
    amazon_scan_mode: str
    seller_sprite_scan_mode: str
    seller_sprite_validation_mode: str
    google_trends_mode: str
    sample_workbook_path: Path
    sample_sheet_name: str
    seller_sprite_growth_export_path: Optional[Path]
    amazon_new_releases_urls: list[str]
    scan_limit_per_source: int
    seller_sprite_product_url_template: Optional[str]
    seller_sprite_browser_profile_dir: Optional[Path]
    seller_sprite_chrome_user_data_dir: Optional[Path]
    seller_sprite_chrome_profile_name: str
    seller_sprite_chrome_executable: Optional[Path]
    seller_sprite_storage_state_path: Path
    seller_sprite_username: Optional[str]
    seller_sprite_password: Optional[str]
    seller_sprite_start_url: str
    seller_sprite_headless: bool


def get_integration_settings() -> IntegrationSettings:
    _load_local_env()
    return IntegrationSettings(
        scan_pipeline_mode=os.getenv("SCAN_PIPELINE_MODE", "hybrid").strip().lower(),
        amazon_scan_mode=os.getenv("AMAZON_SCAN_MODE", "http_html").strip().lower(),
        seller_sprite_scan_mode=os.getenv("SELLER_SPRITE_SCAN_MODE", "product_research_api").strip().lower(),
        seller_sprite_validation_mode=os.getenv("SELLER_SPRITE_VALIDATION_MODE", "browser_rpa").strip().lower(),
        google_trends_mode=os.getenv("GOOGLE_TRENDS_MODE", "live").strip().lower(),
        sample_workbook_path=Path(os.getenv("SCAN_SAMPLE_WORKBOOK", str(DEFAULT_WORKBOOK))).expanduser(),
        sample_sheet_name=os.getenv("SCAN_SAMPLE_SHEET", DEFAULT_SHEET),
        seller_sprite_growth_export_path=_env_path("SELLER_SPRITE_GROWTH_EXPORT_PATH"),
        amazon_new_releases_urls=_env_csv("AMAZON_NEW_RELEASES_URLS") or list(DEFAULT_AMAZON_NEW_RELEASES_URLS),
        scan_limit_per_source=int(os.getenv("SCAN_LIMIT_PER_SOURCE", "200")),
        seller_sprite_product_url_template=os.getenv("SELLER_SPRITE_PRODUCT_URL_TEMPLATE") or None,
        seller_sprite_browser_profile_dir=_env_path("SELLER_SPRITE_BROWSER_PROFILE_DIR"),
        seller_sprite_chrome_user_data_dir=_env_path(
            "SELLER_SPRITE_CHROME_USER_DATA_DIR"
        )
        or _env_path("SELLER_SPRITE_BROWSER_PROFILE_DIR")
        or DEFAULT_AUTOMATION_CHROME_DIR,
        seller_sprite_chrome_profile_name=os.getenv("SELLER_SPRITE_CHROME_PROFILE_NAME", "Default"),
        seller_sprite_chrome_executable=_env_path("SELLER_SPRITE_CHROME_EXECUTABLE")
        or _detect_chrome_executable(),
        seller_sprite_storage_state_path=_env_path("SELLER_SPRITE_STORAGE_STATE_PATH")
        or DEFAULT_STORAGE_STATE_PATH,
        seller_sprite_username=os.getenv("SELLER_SPRITE_USERNAME") or None,
        seller_sprite_password=os.getenv("SELLER_SPRITE_PASSWORD") or None,
        seller_sprite_start_url=os.getenv("SELLER_SPRITE_START_URL", "https://www.sellersprite.com/v2/welcome"),
        seller_sprite_headless=_env_bool("SELLER_SPRITE_HEADLESS", False),
    )


def _env_csv(key: str) -> list[str]:
    value = os.getenv(key, "")
    return [chunk.strip() for chunk in value.split(",") if chunk.strip()]


def _env_path(key: str) -> Optional[Path]:
    value = os.getenv(key)
    if not value:
        return None
    return Path(value).expanduser()


def _env_bool(key: str, default: bool) -> bool:
    value = os.getenv(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _detect_chrome_executable() -> Optional[Path]:
    candidates = [
        Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def _load_local_env() -> None:
    if not PROJECT_ENV_FILE.exists():
        return
    for raw_line in PROJECT_ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = value.strip().strip("'").strip('"')

from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_STATE_PATH = PROJECT_ROOT / "data" / "seller_sprite" / "storage_state.json"


def detect_session_state(body_text: str) -> str:
    normalized = " ".join(body_text.split())
    if _contains_any(
        normalized,
        [
            "退出登录",
            "会员中心",
            "套餐",
            "到期时间",
            "个人中心",
            "账号设置",
            "我的收藏",
            "标准会员",
            "高级会员",
            "子账号",
        ],
    ):
        return "authenticated"
    if _contains_any(normalized, ["未登录", "游客", "登录/注册"]):
        return "guest"
    return "unknown"


def _contains_any(text: str, needles: list[str]) -> bool:
    haystack = text.lower()
    return any(needle.lower() in haystack for needle in needles)

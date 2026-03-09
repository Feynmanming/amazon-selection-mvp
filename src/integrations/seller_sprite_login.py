from __future__ import annotations

from src.integrations.config import IntegrationSettings
from src.integrations.seller_sprite_session import detect_session_state


LOGIN_URL = "https://www.sellersprite.com/cn/w/user/login"


def ensure_authenticated(page, settings: IntegrationSettings, *, return_url: str | None = None) -> str:
    body_text = _safe_body_text(page)
    session_state = detect_session_state(body_text)
    if session_state != "guest":
        _return_to_target(page, return_url)
        return session_state
    if not settings.seller_sprite_username or not settings.seller_sprite_password:
        return session_state

    page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=90000)
    _wait_network_idle(page)
    if detect_session_state(_safe_body_text(page)) != "guest":
        _return_to_target(page, return_url)
        return detect_session_state(_safe_body_text(page))

    _activate_login_form(page)

    username_input = _locate_first(
        page,
        [
            "form#form_signin input[name='email']:visible",
            "input[name='email']:visible",
            "input[type='email']:visible",
            "input[type='text']:visible",
            "form#form_signin input[name='email']",
            "input[name='email']",
        ],
    )
    password_input = _locate_first(
        page,
        [
            "form#form_signin input[name='password_otn']:visible",
            "input[name='password_otn']:visible",
            "input[type='password']:visible",
            "form#form_signin input[name='password_otn']",
            "input[name='password_otn']",
            "input[type='password']",
        ],
    )
    submit_button = _locate_first(
        page,
        [
            "form#form_signin button[type='submit']:visible",
            "form#form_signin button[class*='login_btn']:visible",
            "button[class*='login_btn']:visible",
            "button:has-text('登录'):visible",
            "text=登录",
        ],
    )
    if username_input is None or password_input is None or submit_button is None:
        return detect_session_state(_safe_body_text(page))

    username_input.fill(settings.seller_sprite_username)
    password_input.fill(settings.seller_sprite_password)
    submit_button.click()
    _wait_network_idle(page)
    page.wait_for_timeout(5000)

    _return_to_target(page, return_url)
    return detect_session_state(_safe_body_text(page))


def _activate_login_form(page) -> None:
    for selectors in (
        ["text=账号登录", "button:has-text('账号登录')", "a:has-text('账号登录')", "div:has-text('账号登录')"],
        ["text=密码登录", "button:has-text('密码登录')", "a:has-text('密码登录')", "div:has-text('密码登录')"],
    ):
        target = _locate_first(page, selectors)
        if target is None:
            continue
        try:
            target.click()
            page.wait_for_timeout(1200)
        except Exception:
            continue


def _locate_first(page, selectors: list[str]):
    for selector in selectors:
        try:
            locator = page.locator(selector)
            count = min(locator.count(), 5)
            for index in range(count):
                candidate = locator.nth(index)
                try:
                    if candidate.is_visible():
                        return candidate
                except Exception:
                    continue
            if count > 0:
                return locator.first
        except Exception:
            continue
    return None


def _safe_body_text(page) -> str:
    try:
        return page.locator("body").inner_text()
    except Exception:
        return ""


def _wait_network_idle(page) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=20000)
    except Exception:
        pass


def _return_to_target(page, return_url: str | None) -> None:
    if not return_url:
        return
    try:
        page.goto(return_url, wait_until="domcontentloaded", timeout=90000)
        _wait_network_idle(page)
        page.reload(wait_until="domcontentloaded", timeout=90000)
        _wait_network_idle(page)
    except Exception:
        return

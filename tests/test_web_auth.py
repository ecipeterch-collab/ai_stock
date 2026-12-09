"""휴대폰 키보드가 바꾼 대소문자·공백으로도 로그인된다."""

from fastapi import HTTPException

from web.auth import _login_attempts, authenticate_user
from web.app import render_index_html


def _creds() -> tuple[str, str, str]:
    return ("admin", "Secret_Key", "k" * 32)


def test_login_accepts_mobile_case_and_edge_space(monkeypatch) -> None:
    monkeypatch.setattr("web.auth._web_credentials", _creds)
    _login_attempts.clear()
    res = authenticate_user(" Admin ", "  secret_key\n")
    assert res.access_token
    assert res.token_type == "bearer"


def test_login_accepts_fullwidth_characters(monkeypatch) -> None:
    monkeypatch.setattr("web.auth._web_credentials", _creds)
    _login_attempts.clear()
    res = authenticate_user("Ａｄｍｉｎ", "Ｓｅｃｒｅｔ＿Ｋｅｙ")
    assert res.access_token


def test_login_rejects_wrong_password(monkeypatch) -> None:
    monkeypatch.setattr("web.auth._web_credentials", _creds)
    _login_attempts.clear()
    try:
        authenticate_user("admin", "secret-key")
    except HTTPException as exc:
        assert exc.status_code == 401
        assert "비밀번호" in str(exc.detail)
    else:
        raise AssertionError("wrong password was accepted")


def test_login_form_disables_mobile_autocapitalize() -> None:
    html = render_index_html()
    assert html.count('autocapitalize="none"') >= 2
    assert 'name="username"' in html
    assert 'name="password"' in html
    assert 'id="password-toggle"' in html

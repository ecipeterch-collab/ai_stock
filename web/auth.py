from __future__ import annotations

import secrets
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from config.secrets import load_secrets

try:
    from config.config import web_token_expire_hours
except ImportError:
    web_token_expire_hours = 24

_bearer = HTTPBearer(auto_error=False)
_login_attempts: dict[str, list[float]] = {}
_MAX_LOGIN_ATTEMPTS = 8
_LOGIN_WINDOW_SEC = 300


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


def _web_credentials() -> tuple[str, str, str]:
    s = load_secrets()
    username = s.web_username.strip()
    password = s.web_password
    secret = s.web_secret_key.strip()
    if not username or not password or not secret:
        raise RuntimeError(
            "웹 로그인 설정이 비어 있습니다. "
            "config/local_secrets.py 에 web_username, web_password, web_secret_key 를 설정하세요."
        )
    if len(secret) < 16:
        raise RuntimeError("web_secret_key 는 16자 이상으로 설정하세요.")
    return username, password, secret


def _normalize_login_text(value: str) -> str:
    """휴대폰 키보드가 넣는 대소문자·공백·호환 문자를 로그인 비교용으로 정리한다.

    삼성 인터넷은 아이디 첫 글자를 대문자로 바꾸고, 비밀번호는 마스킹된 채
    소문자로 입력되는 경우가 있다. 자격 증명은 대소문자 없이 비교한다.
    """
    text = unicodedata.normalize("NFKC", value)
    for ch in ("\u200b", "\ufeff", "\u2060"):
        text = text.replace(ch, "")
    return text.strip().casefold()


def _same_secret(left: str, right: str) -> bool:
    return secrets.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def _check_rate_limit(client_key: str) -> None:
    now = datetime.now(timezone.utc).timestamp()
    attempts = _login_attempts.setdefault(client_key, [])
    attempts[:] = [t for t in attempts if now - t < _LOGIN_WINDOW_SEC]
    if len(attempts) >= _MAX_LOGIN_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="로그인 시도가 너무 많습니다. 잠시 후 다시 시도하세요.",
        )


def authenticate_user(username: str, password: str, client_key: str = "global") -> TokenResponse:
    _check_rate_limit(client_key)
    expected_user, expected_pass, secret = _web_credentials()
    ok = _same_secret(
        _normalize_login_text(username), _normalize_login_text(expected_user)
    ) and _same_secret(
        _normalize_login_text(password), _normalize_login_text(expected_pass)
    )
    _login_attempts.setdefault(client_key, []).append(
        datetime.now(timezone.utc).timestamp()
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="아이디 또는 비밀번호가 올바르지 않습니다.",
        )
    expire_hours = max(1, int(web_token_expire_hours))
    expires_delta = timedelta(hours=expire_hours)
    expires_at = datetime.now(timezone.utc) + expires_delta
    token = jwt.encode(
        {"sub": expected_user, "exp": expires_at},
        secret,
        algorithm="HS256",
    )
    return TokenResponse(
        access_token=token,
        expires_in=int(expires_delta.total_seconds()),
    )


def require_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    _, _, secret = _web_credentials()
    try:
        payload = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"],
        )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="토큰이 만료되었거나 유효하지 않습니다.",
        ) from None
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 토큰")
    return str(sub)

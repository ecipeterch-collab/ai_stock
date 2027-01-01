"""HTTP 에러(403 등) 메시지에 키움 응답 본문(return_code)을 포함."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from kiwoom.client import KiwoomClient


def _http_error_response(status: int, body_text: str) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.headers = {}
    response.text = body_text
    response.raise_for_status.side_effect = requests.HTTPError(
        f"{status} Client Error: Forbidden for url: https://mockapi.kiwoom.com/x",
        response=response,
    )
    return response


def test_issue_token_403_message_contains_response_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = KiwoomClient(paper=True)
    monkeypatch.setattr(
        "kiwoom.client.requests.post",
        lambda *_a, **_k: _http_error_response(
            403, '{"return_code":8050,"return_msg":"IP 미등록"}'
        ),
    )
    with pytest.raises(requests.HTTPError) as excinfo:
        client._issue_token()
    assert "8050" in str(excinfo.value)
    assert "IP 미등록" in str(excinfo.value)


def test_post_403_message_contains_response_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = KiwoomClient(paper=True)
    monkeypatch.setattr(client, "_ensure_token", lambda: "tok")
    monkeypatch.setattr(client, "_throttle", lambda: None)
    monkeypatch.setattr(
        "kiwoom.client.requests.post",
        lambda *_a, **_k: _http_error_response(
            403, '{"return_code":8030,"return_msg":"모의/실전 구분 오류"}'
        ),
    )
    with pytest.raises(requests.HTTPError) as excinfo:
        client.post("/api/dostk/acnt", "ka10076", {})
    assert "8030" in str(excinfo.value)
    assert "ka10076" in str(excinfo.value)


def test_post_403_empty_body_keeps_original_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = KiwoomClient(paper=True)
    monkeypatch.setattr(client, "_ensure_token", lambda: "tok")
    monkeypatch.setattr(client, "_throttle", lambda: None)
    monkeypatch.setattr(
        "kiwoom.client.requests.post",
        lambda *_a, **_k: _http_error_response(403, ""),
    )
    with pytest.raises(requests.HTTPError) as excinfo:
        client.post("/api/dostk/acnt", "ka10076", {})
    assert "응답 본문" not in str(excinfo.value)


def test_post_403_long_body_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    client = KiwoomClient(paper=True)
    monkeypatch.setattr(client, "_ensure_token", lambda: "tok")
    monkeypatch.setattr(client, "_throttle", lambda: None)
    monkeypatch.setattr(
        "kiwoom.client.requests.post",
        lambda *_a, **_k: _http_error_response(403, "x" * 2000),
    )
    with pytest.raises(requests.HTTPError) as excinfo:
        client.post("/api/dostk/acnt", "ka10076", {})
    assert len(str(excinfo.value)) < 2000

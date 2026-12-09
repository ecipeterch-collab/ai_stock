"""KiwoomClient 키 출처: 환경변수 > local_secrets.py > config.py."""

from __future__ import annotations

import sys
import types

import pytest

from kiwoom.client import KiwoomClient

_PAPER_ENV = ("KIWOOM_PAPER_APP_KEY", "KIWOOM_PAPER_APP_SECRET")
_REAL_ENV = ("KIWOOM_REAL_APP_KEY", "KIWOOM_REAL_APP_SECRET")


def _clear_env(monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]) -> None:
    for name in names:
        monkeypatch.delenv(name, raising=False)


def test_paper_client_uses_env_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KIWOOM_PAPER_APP_KEY", "ENV_PAPER_KEY")
    monkeypatch.setenv("KIWOOM_PAPER_APP_SECRET", "ENV_PAPER_SECRET")
    client = KiwoomClient(paper=True)
    assert client.app_key == "ENV_PAPER_KEY"
    assert client.app_secret == "ENV_PAPER_SECRET"


def test_real_client_uses_env_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KIWOOM_REAL_APP_KEY", "ENV_REAL_KEY")
    monkeypatch.setenv("KIWOOM_REAL_APP_SECRET", "ENV_REAL_SECRET")
    client = KiwoomClient(paper=False)
    assert client.app_key == "ENV_REAL_KEY"
    assert client.app_secret == "ENV_REAL_SECRET"


def test_client_prefers_local_secrets_over_config(monkeypatch: pytest.MonkeyPatch) -> None:
    stub = types.SimpleNamespace(
        paper_app_key="LOCAL_PAPER_KEY",
        paper_app_secret="LOCAL_PAPER_SECRET",
    )
    monkeypatch.setattr("config.local_secrets", stub, raising=False)
    monkeypatch.setitem(sys.modules, "config.local_secrets", stub)
    _clear_env(monkeypatch, _PAPER_ENV)
    monkeypatch.setattr("config.config.paper_app_key", "CFG_PAPER_KEY")
    monkeypatch.setattr("config.config.paper_app_secret", "CFG_PAPER_SECRET")
    client = KiwoomClient(paper=True)
    assert client.app_key == "LOCAL_PAPER_KEY"
    assert client.app_secret == "LOCAL_PAPER_SECRET"


def test_client_falls_back_to_config_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr("config.local_secrets", raising=False)
    monkeypatch.setitem(sys.modules, "config.local_secrets", None)
    _clear_env(monkeypatch, _PAPER_ENV)
    monkeypatch.setattr("config.config.paper_app_key", "CFG_PAPER_KEY")
    monkeypatch.setattr("config.config.paper_app_secret", "CFG_PAPER_SECRET")
    client = KiwoomClient(paper=True)
    assert client.app_key == "CFG_PAPER_KEY"
    assert client.app_secret == "CFG_PAPER_SECRET"

"""텔레그램 장문 분할 + 폴링 교착 방지 회귀 테스트."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock

from telegram.tel_send import MAX_MESSAGE_LENGTH, send_message, split_message


class _FakeResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {"ok": True}


def _capture_posts(monkeypatch):
    calls: list[dict] = []

    def fake_post(url, json=None, timeout=None):
        calls.append({"url": url, "json": json, "timeout": timeout})
        return _FakeResponse()

    monkeypatch.setattr("telegram.tel_send.requests.post", fake_post)
    return calls


def test_split_message_short_passthrough() -> None:
    assert split_message("짧은 메시지") == ["짧은 메시지"]


def test_split_message_prefers_newlines() -> None:
    line = "x" * 100
    original = "\n".join([line] * 50)
    assert len(original) > MAX_MESSAGE_LENGTH
    chunks = split_message(original)
    assert len(chunks) > 1
    assert all(len(c) <= MAX_MESSAGE_LENGTH for c in chunks)
    assert "\n".join(chunks) == original


def test_split_message_hard_cuts_without_newlines() -> None:
    original = "y" * (MAX_MESSAGE_LENGTH * 2 + 123)
    chunks = split_message(original)
    assert all(len(c) <= MAX_MESSAGE_LENGTH for c in chunks)
    assert "".join(chunks) == original


def test_send_message_short_single_post(monkeypatch) -> None:
    calls = _capture_posts(monkeypatch)
    markup = {"inline_keyboard": []}
    send_message("안녕", reply_markup=markup)
    assert len(calls) == 1
    assert calls[0]["json"]["text"] == "안녕"
    assert calls[0]["json"]["reply_markup"] == markup


def test_send_message_long_splits_and_markup_on_last(monkeypatch) -> None:
    calls = _capture_posts(monkeypatch)
    line = "z" * 100
    original = "\n".join([line] * 50)
    markup = {"inline_keyboard": []}
    send_message(original, reply_markup=markup)
    assert len(calls) > 1
    for call in calls[:-1]:
        assert len(call["json"]["text"]) <= MAX_MESSAGE_LENGTH
        assert "reply_markup" not in call["json"]
    assert len(calls[-1]["json"]["text"]) <= MAX_MESSAGE_LENGTH
    assert calls[-1]["json"]["reply_markup"] == markup
    assert "\n".join(c["json"]["text"] for c in calls) == original


def test_handle_command_unexpected_error_returns_reply() -> None:
    from trading.bot import TelegramTradingBot

    bot = TelegramTradingBot.__new__(TelegramTradingBot)
    reply = bot.handle_command("/report")
    assert reply is not None and reply.startswith("처리 오류")


def test_run_skips_poison_update(monkeypatch) -> None:
    from trading import bot as bot_module

    bot = bot_module.TelegramTradingBot.__new__(bot_module.TelegramTradingBot)
    bot.strategy = MagicMock()
    bot.client = MagicMock()
    bot._stop_auto = threading.Event()
    bot._auto_thread = None

    monkeypatch.setattr(bot_module, "telegram_token", "TEST")
    monkeypatch.setattr(bot_module, "TARGET_CHAT_ID", 1)
    monkeypatch.setattr(bot_module, "mode_label", lambda: "테스트")
    monkeypatch.setattr(bot, "notify", lambda *a, **k: None)
    monkeypatch.setattr(bot, "_skip_backlog", lambda: None)

    seen_offsets: list = []
    poison = {"update_id": 100, "message": {"text": "/report"}}

    def fake_fetch(offset):
        seen_offsets.append(offset)
        if len(seen_offsets) == 1:
            return [poison]
        raise KeyboardInterrupt

    def boom(update):
        raise RuntimeError("poison send failure")

    monkeypatch.setattr(bot, "_fetch_updates", fake_fetch)
    monkeypatch.setattr(bot, "_handle_update", boom)

    bot.run()  # KeyboardInterrupt 경로로 정상 종료돼야 함

    assert seen_offsets == [None, 101]
    bot.strategy.disable.assert_called_once()
    bot.client.revoke_token.assert_called_once()

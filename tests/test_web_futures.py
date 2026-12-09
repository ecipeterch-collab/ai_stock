"""선물 탭 백엔드: 상태/일시중지/청산 파일 브리지."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from web.app import FuturesPauseBody, futures_flatten, futures_pause, futures_status
from web.futures import (
    build_futures_snapshot,
    futures_data_dir,
    request_flatten,
    set_paused,
)


def _write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _status(**over):
    base = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "testnet",
        "symbol": "BTC/USDT:USDT",
        "timeframe": "1h",
        "leverage": 3,
        "dry_run": False,
        "testnet": True,
        "paused": False,
        "halted": False,
        "equity_usdt": 10000.0,
        "position": None,
        "realized_today_usdt": 0.0,
        "last_result": "flat: no cross",
        "error": None,
    }
    base.update(over)
    return base


def _journal_line(**over):
    base = {"ts": datetime.now().isoformat(timespec="seconds"), "event": "close"}
    base.update(over)
    return json.dumps(base, ensure_ascii=False)


def test_snapshot_available(tmp_path):
    _write(tmp_path / "futures_status.json", _status())
    (tmp_path / "futures_trades.jsonl").write_text(
        "\n".join(
            [
                _journal_line(side="long", qty=0.1, pnl_usdt=10.0, reason="take-profit"),
                _journal_line(side="short", qty=0.1, pnl_usdt=-4.0, reason="stop"),
                _journal_line(side="long", qty=0.1, pnl_usdt=100.0, reason="x", dry_run=True),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is True
    assert snap["status"]["mode"] == "testnet"
    assert snap["stats"] == {"count": 2, "realized_usdt": 6.0, "win_rate": 50.0}
    assert len(snap["trades"]) == 3
    assert snap["trades"][0]["pnl_usdt"] == 100.0  # newest first


def test_snapshot_missing(tmp_path):
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is False
    assert "미실행" in snap["reason"]


def test_snapshot_stale(tmp_path):
    old = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
    _write(tmp_path / "futures_status.json", _status(updated_at=old))
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is False
    assert "중지됨" in snap["reason"]


def test_snapshot_corrupt(tmp_path):
    (tmp_path / "futures_status.json").write_text("{nope", encoding="utf-8")
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is False
    assert "오류" in snap["reason"]


def test_pause_roundtrip(tmp_path):
    out = set_paused(True, tmp_path)
    assert out == {"ok": True, "paused": True}
    body = json.loads((tmp_path / "futures_pause.json").read_text(encoding="utf-8"))
    assert body["paused"] is True
    assert set_paused(False, tmp_path)["paused"] is False


def test_flatten_writes_cmd(tmp_path):
    out = request_flatten(tmp_path)
    assert out == {"ok": True, "action": "flatten"}
    cmd = json.loads((tmp_path / "futures_cmd.json").read_text(encoding="utf-8"))
    assert cmd["action"] == "flatten"


def test_endpoints_use_configured_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("web.futures._CONFIGURED_DIR", str(tmp_path))
    assert futures_data_dir() == tmp_path
    _write(tmp_path / "futures_status.json", _status())
    assert futures_status()["available"] is True
    assert futures_pause(FuturesPauseBody(paused=True)) == {"ok": True, "paused": True}
    assert futures_flatten() == {"ok": True, "action": "flatten"}


def test_snapshot_trades_include_symbol_and_positions(tmp_path):
    _write(
        tmp_path / "futures_status.json",
        _status(
            symbols=["BTC/USDT:USDT", "XRP/USDT:USDT"],
            positions=[
                {"symbol": "BTC/USDT:USDT", "side": "long", "contracts": 0.5},
                {"symbol": "XRP/USDT:USDT", "side": "short", "contracts": 10},
            ],
        ),
    )
    (tmp_path / "futures_trades.jsonl").write_text(
        _journal_line(event="open", symbol="XRP/USDT:USDT", side="short", qty=10) + "\n",
        encoding="utf-8",
    )
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is True
    assert snap["trades"][0]["symbol"] == "XRP/USDT:USDT"
    assert [p["symbol"] for p in snap["status"]["positions"]] == [
        "BTC/USDT:USDT",
        "XRP/USDT:USDT",
    ]

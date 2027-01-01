"""선물 탭 백엔드: 상태/일시중지/청산 파일 브리지."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from web.app import FuturesPauseBody, futures_chart, futures_flatten, futures_pause, futures_status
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
    assert snap["stats"] == {
        "count": 2,
        "realized_usdt": 6.0,
        "win_rate": 50.0,
        "pf": 2.5,
        "avg_pnl_usdt": 3.0,
    }
    assert len(snap["trades"]) == 3
    assert snap["trades"][0]["pnl_usdt"] == 100.0  # newest first


def test_snapshot_stats_use_net_pnl_with_legacy_fallback(tmp_path):
    _write(tmp_path / "futures_status.json", _status())
    (tmp_path / "futures_trades.jsonl").write_text(
        "\n".join(
            [
                _journal_line(side="long", qty=0.1, pnl_usdt=10.0, reason="take-profit", net_pnl_usdt=9.0),
                _journal_line(side="short", qty=0.1, pnl_usdt=-4.0, reason="stop"),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    snap = build_futures_snapshot(tmp_path)
    assert snap["stats"] == {
        "count": 2,
        "realized_usdt": 5.0,
        "win_rate": 50.0,
        "pf": 2.25,
        "avg_pnl_usdt": 2.5,
    }
    assert snap["trades"][0]["net_pnl_usdt"] is None  # legacy line, newest first
    assert snap["trades"][1]["net_pnl_usdt"] == 9.0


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


def test_normalize_futures_symbol():
    from web.futures import normalize_futures_symbol

    assert normalize_futures_symbol("BTC") == "BTCUSDT"
    assert normalize_futures_symbol("btcusdt") == "BTCUSDT"
    assert normalize_futures_symbol("BTC/USDT:USDT") == "BTCUSDT"
    with pytest.raises(ValueError):
        normalize_futures_symbol("USDT")
    with pytest.raises(ValueError):
        normalize_futures_symbol("!!!")


def _klines_payload(base, hours=5):
    return [
        [int((base - timedelta(hours=i)).timestamp()) * 1000, "90000", "91000", "89000", "90500", "1.0"]
        for i in range(hours, 0, -1)
    ]


class _KlinesResp:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self._payload).encode("utf-8")


def test_build_futures_chart_maps_klines_and_markers(tmp_path, monkeypatch):
    from web.futures import build_futures_chart

    _write(tmp_path / "futures_status.json", _status(timeframe="1h"))
    base = datetime.now().replace(minute=0, second=0, microsecond=0)
    (tmp_path / "futures_trades.jsonl").write_text(
        "\n".join(
            [
                _journal_line(
                    event="open", symbol="BTC/USDT:USDT", side="long", qty=0.5,
                    entry=90000.0, ts=base.isoformat(timespec="seconds"),
                ),
                _journal_line(
                    event="close", symbol="BTC/USDT:USDT", side="long", qty=0.5,
                    entry=90000.0, exit=91000.0, pnl_usdt=500.0,
                    ts=(base + timedelta(hours=2)).isoformat(timespec="seconds"),
                ),
                _journal_line(
                    event="open", symbol="XRP/USDT:USDT", side="short", qty=10,
                    entry=2.0, ts=base.isoformat(timespec="seconds"),
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    captured = {}

    def _fake_urlopen(req, timeout=15):
        captured["url"] = req.full_url
        return _KlinesResp(_klines_payload(base))

    monkeypatch.setattr("web.futures.urllib.request.urlopen", _fake_urlopen)
    out = build_futures_chart("BTC", tmp_path)
    assert out["error"] is None
    assert out["market"] == "BTCUSDT"
    assert "symbol=BTCUSDT" in captured["url"] and "interval=1h" in captured["url"]
    assert len(out["candles"]) == 5
    assert out["candles"][0]["time"] == int((base - timedelta(hours=5)).timestamp())
    assert [m["type"] for m in out["markers"]] == ["buy", "exit"]
    assert out["markers"][1]["pnl_usdt"] == 500.0


def test_build_futures_chart_invalid_symbol(tmp_path):
    from web.futures import build_futures_chart

    out = build_futures_chart("!!!", tmp_path)
    assert out["candles"] == [] and out["error"]


def test_build_futures_chart_fetch_error_keeps_markers(tmp_path, monkeypatch):
    from web.futures import build_futures_chart

    _write(tmp_path / "futures_status.json", _status())
    (tmp_path / "futures_trades.jsonl").write_text(
        _journal_line(event="open", symbol="BTC/USDT:USDT", side="long", qty=0.5, entry=90000.0) + "\n",
        encoding="utf-8",
    )

    def _boom(req, timeout=15):
        raise OSError("net down")

    monkeypatch.setattr("web.futures.urllib.request.urlopen", _boom)
    out = build_futures_chart("BTC", tmp_path)
    assert out["candles"] == [] and "net down" in out["error"]
    assert len(out["markers"]) == 1


def test_chart_endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr("web.futures._CONFIGURED_DIR", str(tmp_path))
    _write(tmp_path / "futures_status.json", _status())
    monkeypatch.setattr(
        "web.futures.urllib.request.urlopen", lambda req, timeout=15: _KlinesResp([])
    )
    out = futures_chart(symbol="ETH", limit=10)
    assert out["market"] == "ETHUSDT"
    assert out["candles"] == [] and out["error"] is None
def test_snapshot_stats_include_dry_run_in_dry_run_mode(tmp_path):
    _write(
        tmp_path / "futures_status.json",
        _status(mode="dry-run", dry_run=True, testnet=False),
    )
    (tmp_path / "futures_trades.jsonl").write_text(
        "\n".join(
            [
                _journal_line(side="long", qty=0.1, pnl_usdt=10.0, reason="tp", dry_run=True),
                _journal_line(side="short", qty=0.1, pnl_usdt=-4.0, reason="stop", dry_run=True),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is True
    assert snap["stats"] == {
        "count": 2,
        "realized_usdt": 6.0,
        "win_rate": 50.0,
        "pf": 2.5,
        "avg_pnl_usdt": 3.0,
    }


def test_normalize_1000pepe_maps_to_spot():
    from web.futures import normalize_futures_symbol, short_futures_symbol

    assert normalize_futures_symbol("1000PEPE/USDT:USDT") == "PEPEUSDT"
    assert normalize_futures_symbol("1000PEPE") == "PEPEUSDT"
    assert short_futures_symbol("1000PEPE/USDT:USDT") == "PEPE"
    assert normalize_futures_symbol("BTC/USDT:USDT") == "BTCUSDT"


def test_chart_markers_match_1000pepe(tmp_path, monkeypatch):
    from web.futures import build_futures_chart

    _write(tmp_path / "futures_status.json", _status(timeframe="1h"))
    base = datetime.now().replace(minute=0, second=0, microsecond=0)
    (tmp_path / "futures_trades.jsonl").write_text(
        "\n".join(
            [
                _journal_line(
                    event="open", symbol="1000PEPE/USDT:USDT", side="long", qty=1000,
                    entry=0.005, ts=base.isoformat(timespec="seconds"),
                ),
                _journal_line(
                    event="close", symbol="1000PEPE/USDT:USDT", side="long", qty=1000,
                    exit=0.0055, pnl_usdt=500.0, reason="take-profit",
                    ts=(base + timedelta(hours=1)).isoformat(timespec="seconds"),
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    def _fake_urlopen(req, timeout=15):
        assert "symbol=PEPEUSDT" in req.full_url
        return _KlinesResp(_klines_payload(base))

    monkeypatch.setattr("web.futures.urllib.request.urlopen", _fake_urlopen)
    out = build_futures_chart("1000PEPE/USDT:USDT", tmp_path)
    assert out["error"] is None
    assert out["market"] == "PEPEUSDT"
    assert [m["type"] for m in out["markers"]] == ["buy", "exit"]


def test_futures_works_when_stock_market_closed(tmp_path, monkeypatch):
    """주식 휴장(주말·장마감)에도 선물 스냅샷·제어는 정상 동작한다."""
    import trading.market_utils as mu

    monkeypatch.setattr(mu, "is_market_open", lambda now=None: False)
    monkeypatch.setattr(mu, "market_status_text", lambda now=None: "휴장 (주말)")
    _write(tmp_path / "futures_status.json", _status())
    snap = build_futures_snapshot(tmp_path)
    assert snap["available"] is True
    assert set_paused(True, tmp_path) == {"ok": True, "paused": True}
    assert request_flatten(tmp_path) == {"ok": True, "action": "flatten"}


def test_futures_positions_list_and_pnl_colors_wired():
    """선물 탭: 포지션 목록 컨테이너와 손익 색상 클래스가 배선돼 있다."""
    root = Path(__file__).resolve().parents[1]
    app_js = (root / "web" / "static" / "app.js").read_text(encoding="utf-8")
    index_html = (root / "web" / "static" / "index.html").read_text(encoding="utf-8")
    styles_css = (root / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "futures-positions-list" in index_html
    assert "futures-positions-list" in app_js
    assert "futures-position-value" not in app_js
    assert "futures-position-value" not in index_html
    assert "futuresPnlClass" in app_js
    plus_rule = styles_css.split(".pnl-plus")[1].split("}")[0]
    minus_rule = styles_css.split(".pnl-minus")[1].split("}")[0]
    assert "var(--red)" in plus_rule  # 수익 빨강
    assert "var(--accent)" in minus_rule  # 손실 파랑

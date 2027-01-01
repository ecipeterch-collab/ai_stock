"""Coin-futures tab backend: reads the futures bot's file bridge (same VM)."""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

try:
    from config import config as _cfg

    _CONFIGURED_DIR = getattr(_cfg, "futures_data_dir", "")
except ImportError:
    _CONFIGURED_DIR = ""

DEFAULT_DATA_DIR = "/home/ubuntu/apps/ai_coin_futures/data"
STATUS_FILENAME = "futures_status.json"
PAUSE_FILENAME = "futures_pause.json"
CMD_FILENAME = "futures_cmd.json"
JOURNAL_FILENAME = "futures_trades.jsonl"
STALE_AFTER_SEC = 600
RECENT_TRADES_LIMIT = 20
STATS_DAYS = 7
KLINES_HOST = "https://data-api.binance.vision"
KLINES_LIMIT_DEFAULT = 180
KLINES_LIMIT_MAX = 500
CHART_INTERVAL_SEC = {"15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


def futures_data_dir() -> Path:
    return Path(_CONFIGURED_DIR or DEFAULT_DATA_DIR)


def _read_json(path: Path):
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _parse_ts(value) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None


def _journal_events(data_dir: Path, *, tail: int = 500) -> list[dict]:
    try:
        lines = (data_dir / JOURNAL_FILENAME).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    events: list[dict] = []
    for line in lines[-tail:]:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            events.append(row)
    return events


def set_paused(paused: bool, data_dir: Path | None = None) -> dict:
    d = Path(data_dir) if data_dir else futures_data_dir()
    _write_json(
        d / PAUSE_FILENAME,
        {"paused": bool(paused), "ts": datetime.now().isoformat(timespec="seconds")},
    )
    return {"ok": True, "paused": bool(paused)}


def request_flatten(data_dir: Path | None = None) -> dict:
    d = Path(data_dir) if data_dir else futures_data_dir()
    _write_json(
        d / CMD_FILENAME,
        {"action": "flatten", "ts": datetime.now().isoformat(timespec="seconds")},
    )
    return {"ok": True, "action": "flatten"}


def build_futures_snapshot(data_dir: Path | None = None) -> dict:
    d = Path(data_dir) if data_dir else futures_data_dir()
    status_path = d / STATUS_FILENAME
    status = _read_json(status_path)
    if status is None:
        if not status_path.exists():
            reason = "선물 봇 미실행 (VM에서 futures-bot 실행 필요)"
        else:
            reason = "상태 파일 오류"
        return {
            "available": False,
            "reason": reason,
            "status": None,
            "trades": [],
            "stats": {
                "count": 0,
                "realized_usdt": 0.0,
                "win_rate": None,
                "pf": None,
                "avg_pnl_usdt": None,
            },
        }
    updated = _parse_ts(status.get("updated_at"))
    stale_sec = (datetime.now() - updated).total_seconds() if updated else None
    if stale_sec is None or stale_sec > STALE_AFTER_SEC:
        ago = f"{int(stale_sec // 60)}분 전" if stale_sec else "시간 미상"
        return {
            "available": False,
            "reason": f"선물 봇 중지됨 (마지막 기록 {ago})",
            "status": status,
            "trades": [],
            "stats": {
                "count": 0,
                "realized_usdt": 0.0,
                "win_rate": None,
                "pf": None,
                "avg_pnl_usdt": None,
            },
        }
    events = _journal_events(d)
    trades = [
        {
            "ts": e.get("ts", ""),
            "event": e.get("event", ""),
            "symbol": e.get("symbol", ""),
            "side": e.get("side", ""),
            "qty": e.get("qty"),
            "price": e.get("exit", e.get("entry")),
            "pnl_usdt": e.get("pnl_usdt"),
            "net_pnl_usdt": e.get("net_pnl_usdt"),
            "reason": e.get("reason", ""),
            "dry_run": bool(e.get("dry_run")),
        }
        for e in events
        if e.get("event") in ("open", "close", "cmd")
    ][-RECENT_TRADES_LIMIT:][::-1]
    cutoff = datetime.now() - timedelta(days=STATS_DAYS)
    include_dry_run = (status.get("mode") or "") == "dry-run"
    closes = [
        e
        for e in events
        if e.get("event") == "close"
        and (include_dry_run or not e.get("dry_run"))
        and (_parse_ts(e.get("ts")) or datetime.min) >= cutoff
    ]
    pnls: list[float] = []
    for e in closes:
        net_raw = e.get("net_pnl_usdt")
        if net_raw is None:  # lines written before net accounting
            net_raw = e.get("pnl_usdt")
        try:
            pnls.append(float(net_raw or 0.0))
        except (TypeError, ValueError):
            continue
    wins = sum(1 for p in pnls if p > 0)
    gross_profit = sum(p for p in pnls if p > 0)
    gross_loss = -sum(p for p in pnls if p <= 0)
    stats = {
        "count": len(pnls),
        "realized_usdt": round(sum(pnls), 4),
        "win_rate": round(wins / len(pnls) * 100, 1) if pnls else None,
        "pf": round(gross_profit / gross_loss, 2) if gross_loss > 0 else None,
        "avg_pnl_usdt": round(sum(pnls) / len(pnls), 4) if pnls else None,
    }
    return {
        "available": True,
        "reason": None,
        "status": status,
        "trades": trades,
        "stats": stats,
    }


_QUOTES = ("USDT", "BUSD", "USDC", "FDUSD", "TUSD")


def _base_asset(value: str) -> str:
    """BTC / BTCUSDT / BTC/USDT:USDT -> BTC (quote suffix stripped)."""
    text = str(value or "").split("/")[0].split(":")[0]
    base = re.sub(r"[^A-Za-z0-9]", "", text).upper()
    for quote in _QUOTES:
        if base.endswith(quote) and len(base) > len(quote):
            base = base[: -len(quote)]
            break
    return base


def _spot_base(value: str) -> str:
    """Chart base: futures 1000PEPE contract maps to spot PEPE.

    Binance USDT-M lists the contract as 1000PEPEUSDT while spot is
    PEPEUSDT, so strip the 1000 prefix for klines + marker matching.
    """
    base = _base_asset(value)
    if base.startswith("1000") and len(base) > 4:
        base = base[4:]
    return base


def normalize_futures_symbol(value: str) -> str:
    """BTC / BTCUSDT / BTC/USDT:USDT -> BTCUSDT (spot klines market)."""
    base = _spot_base(value)
    if not base or base in _QUOTES or len(base) > 10:
        raise ValueError(f"잘못된 심볼: {value}")
    return base + "USDT"


def short_futures_symbol(value: str) -> str:
    return _spot_base(value)


def fetch_spot_klines(
    market: str, interval: str = "1h", limit: int = KLINES_LIMIT_DEFAULT
) -> list[dict]:
    limit = max(10, min(int(limit), KLINES_LIMIT_MAX))
    url = f"{KLINES_HOST}/api/v3/klines?symbol={market}&interval={interval}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "ai-stock/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            rows = json.loads(res.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"시세 조회 실패: {exc}") from exc
    if isinstance(rows, dict):
        raise RuntimeError(f"시세 조회 실패: {rows.get('msg', rows)}")
    candles: list[dict] = []
    for row in rows:
        try:
            candles.append(
                {
                    "time": int(row[0]) // 1000,
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                }
            )
        except (IndexError, TypeError, ValueError):
            continue
    return candles


def _chart_markers(data_dir: Path, short: str, bucket_sec: int) -> list[dict]:
    markers: list[dict] = []
    if not short:
        return markers
    for e in _journal_events(data_dir):
        if e.get("event") not in ("open", "close"):
            continue
        if short_futures_symbol(e.get("symbol", "")) != short:
            continue
        ts = _parse_ts(e.get("ts"))
        if ts is None:
            continue
        bucket = int(ts.timestamp()) // bucket_sec * bucket_sec
        side = str(e.get("side", "")).lower()
        if e.get("event") == "open":
            markers.append(
                {
                    "time": bucket,
                    "ts": e.get("ts", ""),
                    "type": "buy" if side == "long" else "sell",
                    "price": e.get("entry"),
                    "qty": e.get("qty"),
                }
            )
        else:
            marker_raw = e.get("net_pnl_usdt")
            if marker_raw is None:
                marker_raw = e.get("pnl_usdt")
            try:
                pnl = float(marker_raw or 0.0)
            except (TypeError, ValueError):
                pnl = 0.0
            markers.append(
                {
                    "time": bucket,
                    "ts": e.get("ts", ""),
                    "type": "exit",
                    "price": e.get("exit"),
                    "qty": e.get("qty"),
                    "pnl_usdt": pnl,
                }
            )
    markers.sort(key=lambda m: m["time"])
    return markers


def build_futures_chart(
    symbol: str,
    data_dir: Path | None = None,
    *,
    interval: str = "1h",
    limit: int = KLINES_LIMIT_DEFAULT,
) -> dict:
    d = Path(data_dir) if data_dir else futures_data_dir()
    try:
        market = normalize_futures_symbol(symbol)
    except ValueError as exc:
        return {
            "symbol": symbol,
            "market": None,
            "interval": interval,
            "candles": [],
            "markers": [],
            "error": str(exc),
        }
    short = short_futures_symbol(market)
    status = _read_json(d / STATUS_FILENAME) or {}
    interval = str(status.get("timeframe") or interval)
    if interval not in CHART_INTERVAL_SEC:
        interval = "1h"
    bucket_sec = CHART_INTERVAL_SEC[interval]
    markers = _chart_markers(d, short, bucket_sec)
    try:
        candles = fetch_spot_klines(market, interval, limit)
    except Exception as exc:
        return {
            "symbol": symbol,
            "market": market,
            "interval": interval,
            "candles": [],
            "markers": markers,
            "error": str(exc),
        }
    return {
        "symbol": symbol,
        "market": market,
        "interval": interval,
        "candles": candles,
        "markers": markers,
        "error": None,
    }

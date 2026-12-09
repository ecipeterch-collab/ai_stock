"""Coin-futures tab backend: reads the futures bot's file bridge (same VM)."""

from __future__ import annotations

import json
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
            "stats": {"count": 0, "realized_usdt": 0.0, "win_rate": None},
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
            "stats": {"count": 0, "realized_usdt": 0.0, "win_rate": None},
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
            "reason": e.get("reason", ""),
            "dry_run": bool(e.get("dry_run")),
        }
        for e in events
        if e.get("event") in ("open", "close", "cmd")
    ][-RECENT_TRADES_LIMIT:][::-1]
    cutoff = datetime.now() - timedelta(days=STATS_DAYS)
    closes = [
        e
        for e in events
        if e.get("event") == "close"
        and not e.get("dry_run")
        and (_parse_ts(e.get("ts")) or datetime.min) >= cutoff
    ]
    pnls: list[float] = []
    for e in closes:
        try:
            pnls.append(float(e.get("pnl_usdt") or 0.0))
        except (TypeError, ValueError):
            continue
    wins = sum(1 for p in pnls if p > 0)
    stats = {
        "count": len(pnls),
        "realized_usdt": round(sum(pnls), 4),
        "win_rate": round(wins / len(pnls) * 100, 1) if pnls else None,
    }
    return {
        "available": True,
        "reason": None,
        "status": status,
        "trades": trades,
        "stats": stats,
    }

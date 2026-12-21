"""4시간 진입 가드: 매도 신호가 켜진 종목은 매수 보류 (한도 미소진)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from trading.chart_signals import ChartSignalResult
from trading.market_regime import MarketRegime, RegimeSnapshot
from trading.scoring import CandidateView
from trading.strategy import AutoRunResult, AutoTradingStrategy


def _cand(code="006400", name="삼성SDI", flu=0.5):
    return CandidateView(
        code=code,
        name=name,
        rank=22,
        prev_rank=24,
        flu_rt=flu,
        current_price=470000,
        trade_value="1000000",
        raw={},
    )


def _snap():
    return RegimeSnapshot(
        regime=MarketRegime.HIGH_VOL,
        label=MarketRegime.HIGH_VOL.value,
        bullish_count=27,
        bullish_total=30,
        bullish_ratio=0.9,
        avg_abs_flu_rt=3.33,
        avg_flu_rt=2.5,
        message="고변동",
    )


def _strategy():
    s = AutoTradingStrategy.__new__(AutoTradingStrategy)
    s.client = MagicMock()
    s.client.buy_market.return_value = {"ord_no": "1", "return_msg": "ok"}
    s.positions = MagicMock()
    s.positions.cooldown_minutes_since_exit.return_value = None
    s.journal = MagicMock()
    s.journal.tail.return_value = []
    s.chart = MagicMock()
    s.chart.prune_stale_cache = MagicMock()
    s._cycle_ctx = None
    s._buy_count_date = None
    s._buy_count = 0
    s._buy_notional_krw = 0
    s._trend_buy_count_date = None
    s._trend_buy_count = 0
    s._crash_buy_count_date = None
    s._crash_buy_count = 0
    s._bear_buy_count_date = None
    s._bear_buy_count = 0
    s._chop_buy_count_date = None
    s._chop_buy_count = 0
    s._addon_buys_today = {}
    s._buy_block_until = None
    s._stop_buy_for_day = False
    s._circuit_reset_date = None
    s._breaker_alert_date = None
    s._eod_nobuy_alert_date = None
    s._heartbeat = lambda action, target="": action
    s._in_morning_buy_window = lambda: False
    s.check_order_fill = lambda *a, **k: None
    return s


def _knobs(monkeypatch):
    import trading.strategy as strat_mod

    monkeypatch.setattr(strat_mod, "is_scalping_mode", lambda: False)
    monkeypatch.setattr(strat_mod, "strategy_chop_pullback_enabled", True)
    monkeypatch.setattr(strat_mod, "strategy_chop_max_buys_per_day", 2)
    monkeypatch.setattr(strat_mod, "strategy_chop_chart_min_score", 12.0)
    return strat_mod


def _picked(cand, score):
    return (
        cand,
        11.5,
        ChartSignalResult(True, score, mode="pullback", reasons=["반등양봉"]),
        False,
    )


def _run(strat, cand, snap):
    result = AutoRunResult()
    strat._run_chart_primary_buy(
        result, [], None,
        candidates=[cand], held_codes=set(), snap=snap,
    )
    return result


def test_guard_blocks_buy_when_4h_sell_active(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 12.0))
    strat._chart_4h_reason = MagicMock(
        return_value="4시간 20이평 이탈 (종가 470,000 < 470,125)"
    )
    strat._execute_buy = MagicMock()
    result = _run(strat, cand, _snap())
    strat._execute_buy.assert_not_called()
    assert any("4시간 매도신호 충돌" in msg for msg in result.report)
    assert strat._chop_buy_count == 0


def test_guard_allows_buy_when_4h_clear(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 12.0))
    strat._chart_4h_reason = MagicMock(return_value=None)
    strat._execute_buy = MagicMock()
    _run(strat, cand, _snap())
    strat._execute_buy.assert_called_once()
    assert strat._execute_buy.call_args.kwargs["chop_pullback"] is True


def test_guard_fail_open_when_chart_lookup_fails(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 12.0))
    strat.client.get_minute_chart = MagicMock(side_effect=Exception("boom"))
    strat._execute_buy = MagicMock()
    _run(strat, cand, _snap())
    strat._execute_buy.assert_called_once()

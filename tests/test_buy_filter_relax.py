"""12-10 매수필터 완화: 횡보·고변동 엄격 눌림 + 차트 미통과 최고점 표시."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from trading.chart_signals import ChartSignalResult
from trading.market_regime import MarketRegime, RegimeSnapshot
from trading.scoring import CandidateView
from trading.strategy import AutoRunResult, AutoTradingStrategy


def _cand(code="005930", name="삼성전자", flu=-1.5):
    return CandidateView(
        code=code,
        name=name,
        rank=2,
        prev_rank=5,
        flu_rt=flu,
        current_price=50000,
        trade_value="1000000",
        raw={},
    )


def _snap(regime):
    return RegimeSnapshot(
        regime=regime,
        label=regime.value,
        bullish_count=0,
        bullish_total=0,
        bullish_ratio=0.0,
        avg_abs_flu_rt=0.0,
        avg_flu_rt=0.0,
        message=regime.value,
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
        25.0,
        ChartSignalResult(True, score, mode="pullback", reasons=["반등양봉"]),
        False,
    )


def _run_buy(strat, cand, snap):
    result = AutoRunResult()
    strat._run_chart_primary_buy(
        result, [], None,
        candidates=[cand], held_codes=set(), snap=snap,
    )
    return result


def test_chop_pullback_opens_channel_sideways(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 13.0))
    strat._execute_buy = MagicMock()
    _run_buy(strat, cand, _snap(MarketRegime.SIDEWAYS))
    strat._execute_buy.assert_called_once()
    assert strat._execute_buy.call_args.kwargs["chop_pullback"] is True


def test_chop_pullback_opens_channel_high_vol(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 13.0))
    strat._execute_buy = MagicMock()
    _run_buy(strat, cand, _snap(MarketRegime.HIGH_VOL))
    strat._execute_buy.assert_called_once()
    assert strat._execute_buy.call_args.kwargs["chop_pullback"] is True


def test_chop_pullback_disabled_keeps_channel_closed(monkeypatch):
    strat_mod = _knobs(monkeypatch)
    monkeypatch.setattr(strat_mod, "strategy_chop_pullback_enabled", False)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 13.0))
    strat._execute_buy = MagicMock()
    result = _run_buy(strat, cand, _snap(MarketRegime.SIDEWAYS))
    strat._execute_buy.assert_not_called()
    assert any("채널 없음" in msg for msg in result.report)


def test_chop_buy_daily_limit_blocks_third(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._chop_buy_count = 2
    strat._chop_buy_count_date = date.today()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 13.0))
    strat._execute_buy = MagicMock()
    result = _run_buy(strat, cand, _snap(MarketRegime.HIGH_VOL))
    strat._execute_buy.assert_not_called()
    assert any("횡보·고변동 눌림 한도" in msg for msg in result.report)


def test_chop_chart_min_blocks_low_score(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._pick_chart_primary = MagicMock(return_value=_picked(cand, 10.0))
    strat._execute_buy = MagicMock()
    result = _run_buy(strat, cand, _snap(MarketRegime.SIDEWAYS))
    strat._execute_buy.assert_not_called()
    assert any("횡보·고변동 차트 미달" in msg for msg in result.report)


def test_chop_buy_records_count_without_qty_cap(monkeypatch):
    _knobs(monkeypatch)
    cand = _cand()
    strat = _strategy()
    strat._calc_order_qty = MagicMock(return_value=5)
    result = AutoRunResult()
    strat._execute_buy(
        cand, 25.0, "차트 13점", result, "", channel="pullback",
        chop_pullback=True,
    )
    strat.client.buy_market.assert_called_once()
    args, _kwargs = strat.client.buy_market.call_args
    assert args[1] == 5
    assert strat._chop_buy_count == 1
    assert any("자동매수" in msg for msg in result.events)


def test_chop_limit_shown_in_peek(monkeypatch):
    _knobs(monkeypatch)
    strat = _strategy()
    strat._cycle_ctx = SimpleNamespace(regime=_snap(MarketRegime.SIDEWAYS))
    strat._chop_buy_count = 2
    strat._chop_buy_count_date = date.today()
    reasons = strat.peek_buy_block_reasons()
    assert any("횡보·고변동 눌림" in r for r in reasons)


def test_chart_best_reject_note_shows_top_scorer(monkeypatch):
    _knobs(monkeypatch)
    strat = _strategy()
    strat.chart.evaluate_candidate = MagicMock(
        side_effect=[
            ChartSignalResult(False, 6.0, mode="pullback", reasons=[]),
            ChartSignalResult(False, 4.0, mode="pullback", reasons=[]),
        ]
    )
    cands = [_cand("005930", "삼성전자"), _cand("000660", "SK하이닉스")]
    note = strat._chart_best_reject_note(
        cands, limit=10, allow_momentum=False, allow_pullback=True,
    )
    assert "최고 6점(삼성전자)" in note


def test_chart_best_reject_note_empty_without_modes(monkeypatch):
    _knobs(monkeypatch)
    strat = _strategy()
    note = strat._chart_best_reject_note(
        [_cand()], limit=10, allow_momentum=False, allow_pullback=False,
    )
    assert note == ""

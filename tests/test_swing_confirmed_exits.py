"""Confirmed swing exits: EOD profit-take, confirmed stops, immediate disaster."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from trading.journal_stats import classify_exit_category, classify_exit_mode
from trading.position_tracker import PositionTracker
from trading.strategy import AutoTradingStrategy, HoldingView


def _strategy(monkeypatch, *, eod=False):
    import trading.strategy as strat_mod

    monkeypatch.setattr(strat_mod, 'is_scalping_mode', lambda: False)
    s = AutoTradingStrategy.__new__(AutoTradingStrategy)
    s.client = MagicMock()
    s.positions = MagicMock()
    s.positions.holding_minutes.return_value = 90.0
    s.positions.is_overnight.return_value = False
    monkeypatch.setattr(s, '_is_eod_sell_all_time', lambda now=None: eod)
    monkeypatch.setattr(s, '_is_eod_cut_loss_time', lambda now=None: False)
    return s


def _holding(*, code, name, qty, profit, price=100000):
    return HoldingView(
        code=code,
        name=name,
        qty=qty,
        sellable_qty=qty,
        profit_pct=profit,
        current_price=price,
        purchase_price=price,
        order_code=code,
        raw={},
    )


def _state(*, qty, peak, be_scaled=False):
    return SimpleNamespace(
        entry_qty=qty,
        tp_stage=0,
        peak_profit_pct=peak,
        be_scaled=be_scaled,
        partial_sold=False,
    )


def test_eod_takes_profit_for_non_mega(monkeypatch):
    import trading.strategy as strat_mod

    monkeypatch.setattr(strat_mod, "strategy_eod_profit_take_enabled", True)
    strat = _strategy(monkeypatch, eod=True)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code='002990', name='gumho', qty=10, profit=1.5),
        _state(qty=10, peak=1.8),
    )
    assert reason is not None
    assert reason.startswith('장마감 익절 확보')
    assert qty == 10
    assert classify_exit_category(reason) == 'eod'
    assert classify_exit_mode(reason) == 'swing'


def test_eod_holds_non_mega_loser(monkeypatch):
    strat = _strategy(monkeypatch, eod=True)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code='002990', name='gumho', qty=10, profit=-1.0),
        _state(qty=10, peak=0.5),
    )
    assert reason is None
    assert qty == 0


def test_eod_holds_mega_winner(monkeypatch):
    strat = _strategy(monkeypatch, eod=True)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code='005930', name='samsung', qty=4, profit=1.5),
        _state(qty=4, peak=1.8),
    )
    assert reason is None
    assert qty == 0


def test_eod_holds_small_profit(monkeypatch):
    strat = _strategy(monkeypatch, eod=True)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code='002990', name='gumho', qty=10, profit=0.5),
        _state(qty=10, peak=0.8),
    )
    assert reason is None
    assert qty == 0


def test_mega_stop_evaluates_at_minus_four(monkeypatch):
    strat = _strategy(monkeypatch)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code='005930', name='samsung', qty=2, profit=-4.2),
        _state(qty=2, peak=0.0),
    )
    assert reason is not None
    assert reason.startswith('손절')
    assert qty == 2


def test_stop_confirm_resets_after_recovery(tmp_path):
    strat = AutoTradingStrategy.__new__(AutoTradingStrategy)
    strat.positions = PositionTracker(path=tmp_path / 'positions.json')
    strat.positions.register('002990', 'gumho', 100000, entry_qty=10)

    reason = '손절 (-2.60% <= -2.5%)'
    assert strat._confirm_exit_signal('002990', reason) is None
    assert strat._confirm_exit_signal('002990', None) is None
    assert strat._confirm_exit_signal('002990', reason) is None
    assert strat._confirm_exit_signal('002990', reason) == reason


def test_disaster_stop_fires_immediately(tmp_path):
    strat = AutoTradingStrategy.__new__(AutoTradingStrategy)
    strat.positions = PositionTracker(path=tmp_path / 'positions.json')
    strat.positions.register('005930', 'samsung', 265248, entry_qty=100)

    reason = '재해 손절 (-5.33% <= -5%)'
    assert strat._confirm_exit_signal('005930', reason) == reason


def test_disaster_evaluates_before_stop(monkeypatch):
    strat = _strategy(monkeypatch)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code='005930', name='samsung', qty=2, profit=-5.5),
        _state(qty=2, peak=0.0),
    )
    assert reason is not None
    assert reason.startswith('재해 손절')
    assert qty == 2

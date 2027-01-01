"""1.5R·0.1%·월한도·추격금지·점수묶음·뉴스하드블록."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from trading.scoring import CandidateView, score_buckets, score_candidate
from trading.strategy import AutoTradingStrategy, HoldingView


def _strategy(monkeypatch: pytest.MonkeyPatch) -> AutoTradingStrategy:
    import trading.strategy as strat_mod

    monkeypatch.setattr(strat_mod, "is_scalping_mode", lambda: False)
    s = AutoTradingStrategy.__new__(AutoTradingStrategy)
    s.client = MagicMock()
    s.positions = MagicMock()
    s.positions.holding_minutes.return_value = 90.0
    s.positions.is_overnight.return_value = False
    monkeypatch.setattr(s, "_is_eod_sell_all_time", lambda now=None: False)
    monkeypatch.setattr(s, "_is_eod_cut_loss_time", lambda now=None: False)
    return s


def _holding(*, code: str, profit: float, qty: int = 2) -> HoldingView:
    return HoldingView(
        code=code, name=code, qty=qty, sellable_qty=qty, profit_pct=profit,
        current_price=100000, purchase_price=100000, order_code=code, raw={},
    )


def _state(*, qty: int, peak: float) -> SimpleNamespace:
    return SimpleNamespace(
        entry_qty=qty, tp_stage=0, peak_profit_pct=peak,
        be_scaled=False, partial_sold=False,
    )


def test_take_profit_other_at_375(monkeypatch: pytest.MonkeyPatch) -> None:
    strat = _strategy(monkeypatch)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code="002990", profit=3.80), _state(qty=2, peak=3.80))
    assert reason is not None and reason.startswith("익절")
    assert qty == 2


def test_take_profit_mega_at_6(monkeypatch: pytest.MonkeyPatch) -> None:
    strat = _strategy(monkeypatch)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code="005930", profit=6.20), _state(qty=2, peak=6.20))
    assert reason is not None and reason.startswith("익절")
    assert qty == 2


def test_below_take_profit_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    strat = _strategy(monkeypatch)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code="002990", profit=3.00), _state(qty=2, peak=3.00))
    assert reason is None
    assert qty == 0


def test_eod_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    strat = _strategy(monkeypatch)
    monkeypatch.setattr(strat, "_is_eod_sell_all_time", lambda now=None: True)
    reason, qty, _ = strat._evaluate_sell(
        _holding(code="002990", profit=2.00), _state(qty=2, peak=2.00))
    assert reason is None
    assert qty == 0


def test_risk_cap_trims_but_keeps_single_share(monkeypatch: pytest.MonkeyPatch) -> None:
    strat = AutoTradingStrategy.__new__(AutoTradingStrategy)
    monkeypatch.setattr(strat, "_funds_krw", lambda: 500_000_000)
    # 상한 50만원 / 주당 최대손실 2만원 = 25주
    assert strat._apply_risk_cap(100, 500000) == 25
    assert strat._apply_risk_cap(1, 500000) == 1
    assert strat._apply_risk_cap(0, 500000) == 0


def test_manual_buy_blocked_on_excess_risk(monkeypatch: pytest.MonkeyPatch) -> None:
    strat = AutoTradingStrategy.__new__(AutoTradingStrategy)
    monkeypatch.setattr(strat, "_funds_krw", lambda: 500_000_000)
    monkeypatch.setattr(strat, "_daily_remaining_krw", lambda: 10_000_000_000)
    msg = strat.manual_buy_block(100, 500000)
    assert msg is not None and "1회 손실 한도" in msg
    assert strat.manual_buy_block(1, 50000) is None


def test_monthly_halt_blocks_and_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    import trading.account_pnl as pnl_mod
    import trading.account_settings as acct_mod

    strat = AutoTradingStrategy.__new__(AutoTradingStrategy)
    monkeypatch.setattr(acct_mod, "get_initial_capital", lambda: 500_000_000)
    monkeypatch.setattr(pnl_mod, "month_net_pnl_krw", lambda month: -15_000_000)
    msg = strat._monthly_loss_blocks_buy()
    assert msg is not None and "월 손실 한도" in msg
    strat2 = AutoTradingStrategy.__new__(AutoTradingStrategy)
    monkeypatch.setattr(pnl_mod, "month_net_pnl_krw", lambda month: -5_000_000)
    assert strat2._monthly_loss_blocks_buy() is None


def test_month_net_pnl_empty_journal(tmp_path) -> None:
    from trading.account_pnl import month_net_pnl_krw

    assert month_net_pnl_krw("2026-12", path=tmp_path / "empty.jsonl") == 0


def test_score_buckets_cap_momentum() -> None:
    cand = CandidateView(
        code="005930", name="삼성전자", rank=1, prev_rank=16, flu_rt=0.0,
        current_price=50000, trade_value="100000000", raw={},
    )
    total, buckets = score_buckets(cand)
    assert buckets["trend"] == 10.0
    assert buckets["momentum"] == 25.0
    assert buckets["volume"] == 2.0
    assert total == 37.0
    assert score_candidate(cand) == 37.0


def test_score_buckets_small_candidate_untouched() -> None:
    cand = CandidateView(
        code="002990", name="금호건설", rank=10, prev_rank=12, flu_rt=0.0,
        current_price=5000, trade_value="5000000", raw={},
    )
    total, buckets = score_buckets(cand)
    assert buckets["momentum"] == 3.0 + 5.0  # rank 10→3점 + 개선 2→5점
    assert total == 10.0 + 8.0 + 0.5


def test_news_hard_block_below_minus_070() -> None:
    from trading.news_analyzer import MarketNewsContext
    from trading.news_priority import apply_bullish_news_override, news_score_gate

    ctx = MarketNewsContext(
        sentiment=-0.75, risk_score=0.30, allow_buy=True,
        defensive_mode=False, score_adjustment=-4.0,
    )
    apply_bullish_news_override(ctx, strong_market=True)
    hard_stop, _adjusted, note = news_score_gate(base_score=25.0, news=ctx)
    assert hard_stop is True
    assert "중단" in note


def test_news_score_clamped_to_bucket() -> None:
    from trading.news_analyzer import MarketNewsContext
    from trading.news_priority import news_score_gate

    ctx = MarketNewsContext(
        sentiment=-0.40, risk_score=0.30, allow_buy=True,
        defensive_mode=False, score_adjustment=-99.0,
    )
    hard_stop, adjusted, _note = news_score_gate(base_score=25.0, news=ctx)
    assert hard_stop is False
    assert adjusted == 25.0 - 6.0


def test_monthly_cache_refreshes_after_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    import trading.account_pnl as pnl_mod
    import trading.account_settings as acct_mod

    strat = AutoTradingStrategy.__new__(AutoTradingStrategy)
    monkeypatch.setattr(acct_mod, "get_initial_capital", lambda: 500_000_000)
    calls = {"n": 0}

    def fake_net(month: str) -> int:
        calls["n"] += 1
        return -1_000_000

    monkeypatch.setattr(pnl_mod, "month_net_pnl_krw", fake_net)
    assert strat._monthly_loss_blocks_buy() is None
    assert calls["n"] == 1
    assert strat._monthly_loss_blocks_buy() is None
    assert calls["n"] == 1  # cached
    month, stamp, net = strat._monthly_cache
    strat._monthly_cache = (month, stamp - 610.0, net)  # force stale
    assert strat._monthly_loss_blocks_buy() is None
    assert calls["n"] == 2

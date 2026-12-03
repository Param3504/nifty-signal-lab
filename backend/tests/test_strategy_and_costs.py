import pandas as pd
import pytest

from app.backtest.costs import CostModel
from app.strategies.baseline import crossover_signals


def test_crossover_buy_then_sell():
    closes = [10] * 6 + [11, 12, 13, 14, 15] + [14, 12, 10, 8, 6, 4]
    signals = crossover_signals(pd.Series(closes, dtype=float), 2, 4)
    assert signals["buy"].sum() == 1
    assert signals["sell"].sum() == 1
    assert signals["buy"].idxmax() < signals["sell"].idxmax()


def test_no_signals_before_slow_window_fills():
    signals = crossover_signals(pd.Series(range(1, 30), dtype=float), 3, 10)
    assert not signals["buy"].iloc[:9].any()
    assert not signals["sell"].iloc[:9].any()


def test_fast_must_be_smaller_than_slow():
    with pytest.raises(ValueError):
        crossover_signals(pd.Series([1.0, 2.0, 3.0]), 5, 5)


def test_costs_are_positive_and_buy_pays_stamp_duty():
    costs = CostModel()
    assert costs.side_cost_pct("buy") > costs.side_cost_pct("sell") > 0
    assert costs.round_trip_pct() > 2 * costs.slippage_pct


def test_zero_cost_model_has_zero_round_trip():
    costs = CostModel(
        brokerage_pct=0,
        stt_pct=0,
        stamp_duty_buy_pct=0,
        exchange_pct=0,
        sebi_pct=0,
        slippage_pct=0,
    )
    assert costs.round_trip_pct() == 0

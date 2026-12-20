import numpy as np
import pandas as pd

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, compute_metrics, run_backtest

ZERO = CostModel(
    brokerage_pct=0,
    stt_pct=0,
    stamp_duty_buy_pct=0,
    exchange_pct=0,
    sebi_pct=0,
    slippage_pct=0,
)


def injected(length, buys=(), sells=()):
    return pd.DataFrame(
        {
            "buy": [i in buys for i in range(length)],
            "sell": [i in sells for i in range(length)],
        }
    )


def test_target_hit_gives_profit(make_candles):
    candles = make_candles([100, 100, 100, 100, 100, 100], spread=0.0)
    candles.loc[3, "high"] = 105.0
    params = StrategyParams(target_pct=4.0, stop_pct=2.0, time_limit_days=10)
    result = run_backtest(candles, params, costs=ZERO, signals=injected(6, buys={1}))
    trade = result["trades"][0]
    assert trade["reason"] == "target"
    assert trade["exit_price"] == 104.0
    assert trade["pnl"] > 0


def test_stop_hit_gives_loss(make_candles):
    candles = make_candles([100] * 6)
    candles.loc[3, "low"] = 97.0
    params = StrategyParams(target_pct=4.0, stop_pct=2.0, time_limit_days=10)
    result = run_backtest(candles, params, costs=ZERO, signals=injected(6, buys={1}))
    trade = result["trades"][0]
    assert trade["reason"] == "stop"
    assert trade["exit_price"] == 98.0
    assert trade["pnl"] < 0


def test_stop_wins_when_both_levels_touch_same_bar(make_candles):
    candles = make_candles([100] * 6)
    candles.loc[3, "low"] = 90.0
    candles.loc[3, "high"] = 110.0
    params = StrategyParams(target_pct=4.0, stop_pct=2.0, time_limit_days=10)
    result = run_backtest(candles, params, costs=ZERO, signals=injected(6, buys={1}))
    assert result["trades"][0]["reason"] == "stop"


def test_time_limit_exit(make_candles):
    candles = make_candles([100] * 10)
    params = StrategyParams(target_pct=10.0, stop_pct=10.0, time_limit_days=3)
    result = run_backtest(candles, params, costs=ZERO, signals=injected(10, buys={1}))
    assert result["trades"][0]["reason"] == "time"
    assert result["trades"][0]["entry_date"] != result["trades"][0]["exit_date"]


def test_sell_signal_exits_at_next_open(make_candles):
    candles = make_candles([100, 100, 100, 100, 102, 102, 102, 102])
    params = StrategyParams(target_pct=20.0, stop_pct=20.0, time_limit_days=50)
    result = run_backtest(candles, params, costs=ZERO, signals=injected(8, buys={0}, sells={3}))
    trade = result["trades"][0]
    assert trade["reason"] == "signal"
    assert trade["exit_price"] == 102.0


def test_open_position_closed_at_end(make_candles):
    candles = make_candles([100, 100, 100, 100, 100])
    params = StrategyParams(target_pct=50.0, stop_pct=50.0, time_limit_days=50)
    result = run_backtest(candles, params, costs=ZERO, signals=injected(5, buys={0}))
    assert result["trades"][-1]["reason"] == "end"


def test_costs_reduce_final_equity(make_candles):
    candles = make_candles([100, 100, 100, 100, 100, 100])
    candles.loc[3, "high"] = 105.0
    params = StrategyParams(target_pct=4.0, stop_pct=2.0, time_limit_days=10)
    free = run_backtest(candles, params, costs=ZERO, signals=injected(6, buys={1}))
    paid = run_backtest(candles, params, costs=CostModel(), signals=injected(6, buys={1}))
    assert paid["metrics"]["final_equity"] < free["metrics"]["final_equity"]
    assert paid["metrics"]["total_fees"] > 0


def test_equity_curve_matches_candle_count(make_candles):
    candles = make_candles([100 + i for i in range(60)])
    result = run_backtest(candles, StrategyParams(fast=3, slow=10), costs=CostModel())
    assert len(result["equity"]) == len(candles)
    assert result["metrics"]["max_drawdown_pct"] <= 0


def test_sharpe_is_none_for_flat_equity(make_candles):
    result = run_backtest(make_candles([100] * 10), StrategyParams())
    assert result["metrics"]["sharpe_ratio"] is None


def test_sortino_is_none_without_losing_days(make_candles):
    candles = make_candles([100, 101, 102, 103])
    equity = pd.Series([100000.0, 101000.0, 102000.0, 103000.0])
    assert compute_metrics(equity, [], candles, 100000.0)["sortino_ratio"] is None


def test_sortino_matches_downside_deviation(make_candles):
    candles = make_candles([100, 101, 102, 103, 104])
    equity = pd.Series([100000.0, 101000.0, 100500.0, 102000.0, 103000.0])
    daily = equity.pct_change().dropna()
    downside = np.sqrt((np.minimum(daily, 0.0) ** 2).mean())
    expected = round(float(daily.mean() / downside * np.sqrt(252)), 2)
    assert compute_metrics(equity, [], candles, 100000.0)["sortino_ratio"] == expected


def test_sharpe_matches_equity_returns(make_candles):
    candles = make_candles([100, 101, 102, 103, 104])
    equity = pd.Series([100000.0, 101000.0, 100500.0, 102000.0, 103000.0])
    daily = equity.pct_change().dropna()
    expected = round(float(daily.mean() / daily.std() * np.sqrt(252)), 2)
    assert compute_metrics(equity, [], candles, 100000.0)["sharpe_ratio"] == expected


def test_max_drawdown_days_is_zero_for_rising_equity(make_candles):
    candles = make_candles([100, 101, 102, 103])
    equity = pd.Series([100000.0, 101000.0, 102000.0, 103000.0])
    assert compute_metrics(equity, [], candles, 100000.0)["max_drawdown_days"] == 0


def test_max_drawdown_days_counts_longest_underwater_run(make_candles):
    candles = make_candles([100] * 8)
    equity = pd.Series([100.0, 99.0, 98.0, 100.0, 101.0, 100.5, 100.2, 102.0])
    assert compute_metrics(equity, [], candles, 100.0)["max_drawdown_days"] == 2


def test_calmar_is_none_without_drawdown(make_candles):
    candles = make_candles([100, 101, 102, 103])
    equity = pd.Series([100000.0, 101000.0, 102000.0, 103000.0])
    assert compute_metrics(equity, [], candles, 100000.0)["calmar_ratio"] is None


def test_calmar_is_cagr_over_max_drawdown(make_candles):
    candles = make_candles([100] * 8)
    equity = pd.Series([100.0, 99.0, 98.0, 100.0, 101.0, 100.5, 100.2, 102.0])
    cagr = ((102.0 / 100.0) ** (1 / ((candles["date"].iloc[-1] - candles["date"].iloc[0]).days / 365.25)) - 1) * 100
    assert compute_metrics(equity, [], candles, 100.0)["calmar_ratio"] == round(cagr / 2.0, 2)


def test_exposure_is_zero_without_trades(make_candles):
    candles = make_candles([100, 101, 102, 103])
    equity = pd.Series([100.0, 100.0, 100.0, 100.0])
    assert compute_metrics(equity, [], candles, 100.0)["exposure_pct"] == 0.0


def test_exposure_counts_days_held(make_candles):
    candles = make_candles([100] * 10)
    dates = candles["date"].dt.strftime("%Y-%m-%d").tolist()
    trades = [{"entry_date": dates[2], "exit_date": dates[6], "pnl": 1.0, "return_pct": 1.0, "fees": 0.0}]
    equity = pd.Series([100.0] * 10)
    assert compute_metrics(equity, trades, candles, 100.0)["exposure_pct"] == 40.0


def test_max_consecutive_losses_is_zero_without_trades(make_candles):
    candles = make_candles([100, 101, 102, 103])
    equity = pd.Series([100.0] * 4)
    assert compute_metrics(equity, [], candles, 100.0)["max_consecutive_losses"] == 0


def test_max_consecutive_losses_counts_longest_run(make_candles):
    candles = make_candles([100] * 10)
    dates = candles["date"].dt.strftime("%Y-%m-%d").tolist()
    pnls = [1.0, -1.0, -2.0, 3.0, -1.0, -1.0, -1.0, 2.0]
    trades = [
        {"entry_date": dates[0], "exit_date": dates[1], "pnl": p, "return_pct": p, "fees": 0.0}
        for p in pnls
    ]
    equity = pd.Series([100.0] * 10)
    assert compute_metrics(equity, trades, candles, 100.0)["max_consecutive_losses"] == 3


def test_payoff_ratio_is_average_win_over_average_loss(make_candles):
    candles = make_candles([100] * 10)
    dates = candles["date"].dt.strftime("%Y-%m-%d").tolist()
    pnls = [6.0, 2.0, -1.0, -3.0]
    trades = [
        {"entry_date": dates[0], "exit_date": dates[1], "pnl": p, "return_pct": p, "fees": 0.0}
        for p in pnls
    ]
    equity = pd.Series([100.0] * 10)
    assert compute_metrics(equity, trades, candles, 100.0)["payoff_ratio"] == 2.0


def test_payoff_ratio_is_none_without_wins_or_losses(make_candles):
    candles = make_candles([100] * 4)
    equity = pd.Series([100.0] * 4)
    assert compute_metrics(equity, [], candles, 100.0)["payoff_ratio"] is None
    trades = [{"entry_date": "2020-01-01", "exit_date": "2020-01-02", "pnl": 1.0, "return_pct": 1.0, "fees": 0.0}]
    assert compute_metrics(equity, trades, candles, 100.0)["payoff_ratio"] is None


def test_avg_holding_days_is_mean_calendar_days_per_trade(make_candles):
    candles = make_candles([100] * 10)
    trades = [
        {"entry_date": "2020-01-01", "exit_date": "2020-01-03", "pnl": 1.0, "return_pct": 1.0, "fees": 0.0},
        {"entry_date": "2020-01-06", "exit_date": "2020-01-11", "pnl": -1.0, "return_pct": -1.0, "fees": 0.0},
    ]
    equity = pd.Series([100.0] * 10)
    assert compute_metrics(equity, trades, candles, 100.0)["avg_holding_days"] == 3.5


def test_avg_holding_days_is_none_without_trades(make_candles):
    candles = make_candles([100] * 4)
    equity = pd.Series([100.0] * 4)
    assert compute_metrics(equity, [], candles, 100.0)["avg_holding_days"] is None


def test_excess_vs_buy_hold_is_strategy_minus_buy_hold_return(make_candles):
    candles = make_candles([100, 110, 120, 125])
    equity = pd.Series([100.0, 105.0, 110.0, 115.0])
    metrics = compute_metrics(equity, [], candles, 100.0)
    assert metrics["buy_hold_return_pct"] == 25.0
    assert metrics["excess_vs_buy_hold_pct"] == -10.0


def test_equity_ignores_future_candles(make_candles):
    rng = np.random.default_rng(7)
    closes = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, 400)))
    candles = make_candles(closes, spread=0.8)
    params = StrategyParams(fast=5, slow=15, time_limit_days=8)
    cut = 250
    full = run_backtest(candles, params, costs=CostModel())
    partial = run_backtest(candles.iloc[:cut].copy(), params, costs=CostModel())
    assert full["trades"]
    assert [p["equity"] for p in partial["equity"][: cut - 1]] == [f["equity"] for f in full["equity"][: cut - 1]]

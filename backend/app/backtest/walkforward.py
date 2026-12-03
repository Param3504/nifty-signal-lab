from dataclasses import replace
from itertools import product

import pandas as pd

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, compute_metrics, run_backtest
from app.strategies.baseline import crossover_signals

DEFAULT_FAST = (5, 10, 20)
DEFAULT_SLOW = (30, 50, 100, 200)


def _score(metrics: dict) -> float:
    return metrics["total_return_pct"] / max(1.0, abs(metrics["max_drawdown_pct"]))


def _best_on_train(
    train: pd.DataFrame,
    base: StrategyParams,
    combos: list[tuple[int, int]],
    costs: CostModel,
    capital: float,
) -> tuple[StrategyParams, dict]:
    best_params = None
    best_metrics: dict = {}
    best_score = float("-inf")
    for fast, slow in combos:
        params = replace(base, fast=fast, slow=slow)
        metrics = run_backtest(train, params, costs=costs, initial_capital=capital)["metrics"]
        score = _score(metrics)
        if score > best_score:
            best_params, best_metrics, best_score = params, metrics, score
    return best_params, best_metrics


def _day(value) -> str:
    return value.strftime("%Y-%m-%d")


def walk_forward(
    candles: pd.DataFrame,
    base: StrategyParams,
    train_days: int = 756,
    test_days: int = 252,
    fast_grid=DEFAULT_FAST,
    slow_grid=DEFAULT_SLOW,
    costs: CostModel | None = None,
    initial_capital: float = 100000.0,
) -> dict:
    costs = costs or CostModel()
    frame = candles.reset_index(drop=True)
    if len(frame) < train_days + test_days:
        raise ValueError("Not enough history for one train and test fold")
    combos = [
        (fast, slow)
        for fast, slow in product(fast_grid, slow_grid)
        if fast < slow and slow + 2 <= train_days
    ]
    if not combos:
        raise ValueError("No valid fast and slow combinations for this training window")

    folds: list[dict] = []
    equity: list[dict] = []
    trades: list[dict] = []
    capital = initial_capital
    start = 0
    tested_until = train_days

    while start + train_days + test_days <= len(frame):
        window = frame.iloc[start : start + train_days + test_days].reset_index(drop=True)
        train = window.iloc[:train_days].reset_index(drop=True)
        test = window.iloc[train_days:].reset_index(drop=True)
        params, train_metrics = _best_on_train(train, base, combos, costs, initial_capital)
        signals = crossover_signals(window["close"], params.fast, params.slow)
        signals = signals.iloc[train_days:].reset_index(drop=True)
        result = run_backtest(test, params, costs=costs, initial_capital=capital, signals=signals)

        equity.extend(result["equity"])
        trades.extend(result["trades"])
        test_buy_hold = (test["close"].iloc[-1] / test["close"].iloc[0] - 1) * 100
        folds.append(
            {
                "train_start": _day(train["date"].iloc[0]),
                "train_end": _day(train["date"].iloc[-1]),
                "test_start": _day(test["date"].iloc[0]),
                "test_end": _day(test["date"].iloc[-1]),
                "fast": params.fast,
                "slow": params.slow,
                "train_return_pct": train_metrics["total_return_pct"],
                "test_return_pct": round(
                    (result["metrics"]["final_equity"] / capital - 1) * 100, 2
                ),
                "test_buy_hold_pct": round(float(test_buy_hold), 2),
                "test_trades": result["metrics"]["trades"],
            }
        )
        capital = result["metrics"]["final_equity"]
        tested_until = start + train_days + test_days
        start += test_days

    out_of_sample = frame.iloc[train_days:tested_until].reset_index(drop=True)
    equity_series = pd.Series([point["equity"] for point in equity])
    metrics = compute_metrics(equity_series, trades, out_of_sample, initial_capital)
    return {
        "metrics": metrics,
        "folds": folds,
        "equity": equity,
        "fold_count": len(folds),
        "positive_folds": sum(1 for fold in folds if fold["test_return_pct"] > 0),
        "trade_count": len(trades),
        "train_days": train_days,
        "test_days": test_days,
    }

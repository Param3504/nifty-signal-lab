import numpy as np
import pandas as pd

from app.backtest.costs import CostModel

LOOKBACK = 252
SKIP = 21
TREND_DAYS = 200
EXECUTION_LAG = 2


def rank_stocks(closes: pd.DataFrame, at: int | None = None) -> pd.DataFrame:
    position = len(closes) - 1 if at is None else at
    if position < LOOKBACK + SKIP:
        return pd.DataFrame(columns=["symbol", "momentum_pct", "volatility_pct", "score", "above_200d"])
    window = closes.iloc[: position + 1]
    last = window.iloc[-1]
    momentum = window.iloc[-1 - SKIP] / window.iloc[-1 - LOOKBACK] - 1
    volatility = window.pct_change().iloc[-LOOKBACK:].std() * np.sqrt(252)
    trend = window.iloc[-TREND_DAYS:].mean()
    table = pd.DataFrame(
        {
            "symbol": closes.columns,
            "momentum_pct": (momentum * 100).to_numpy(),
            "volatility_pct": (volatility * 100).to_numpy(),
            "score": (momentum / volatility.replace(0, np.nan)).to_numpy(),
            "above_200d": (last > trend).to_numpy(),
        }
    )
    table = table.dropna(subset=["score"])
    return table.sort_values("score", ascending=False).reset_index(drop=True)


def _picks(closes: pd.DataFrame, position: int, top_n: int) -> list[str]:
    table = rank_stocks(closes, position)
    eligible = table[(table["momentum_pct"] > 0) & table["above_200d"]]
    return eligible["symbol"].head(top_n).tolist()


def backtest_momentum(
    closes: pd.DataFrame,
    top_n: int = 10,
    rebalance_days: int = 21,
    costs: CostModel | None = None,
    initial_capital: float = 100000.0,
) -> dict:
    costs = costs or CostModel()
    closes = closes.dropna(how="all").ffill(limit=5)
    start = LOOKBACK + SKIP
    if len(closes) < start + rebalance_days * 3:
        raise ValueError("Not enough history for the momentum test")

    returns = closes.pct_change().fillna(0.0)
    weights = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
    current = pd.Series(0.0, index=closes.columns)
    cost_per_unit = costs.round_trip_pct() / 200
    charge = pd.Series(0.0, index=closes.index)
    rebalances = []

    for position in range(start, len(closes) - EXECUTION_LAG, rebalance_days):
        chosen = _picks(closes, position, top_n)
        target = pd.Series(0.0, index=closes.columns)
        if chosen:
            target[chosen] = 1.0 / len(chosen)
        turnover = float((target - current).abs().sum())
        effective = position + EXECUTION_LAG
        charge.iloc[effective] += turnover * cost_per_unit
        weights.iloc[effective] = target
        rebalances.append({"date": closes.index[position].strftime("%Y-%m-%d"), "picks": chosen, "turnover": round(turnover, 3)})
        current = target

    active = weights.ffill().fillna(0.0)
    shifted = active.shift(1).fillna(0.0)
    daily = (shifted * returns).sum(axis=1) - charge
    daily.iloc[: start + EXECUTION_LAG] = 0.0

    equity = (1 + daily.iloc[start + EXECUTION_LAG :]).cumprod() * initial_capital
    benchmark = (1 + returns.mean(axis=1).iloc[start + EXECUTION_LAG :]).cumprod() * initial_capital
    years = max(len(equity) / 252, 1e-9)
    drawdown = (equity / equity.cummax() - 1).min() * 100
    bench_drawdown = (benchmark / benchmark.cummax() - 1).min() * 100

    return {
        "metrics": {
            "total_return_pct": round(float(equity.iloc[-1] / initial_capital - 1) * 100, 2),
            "cagr_pct": round(float((equity.iloc[-1] / initial_capital) ** (1 / years) - 1) * 100, 2),
            "max_drawdown_pct": round(float(drawdown), 2),
            "benchmark_return_pct": round(float(benchmark.iloc[-1] / initial_capital - 1) * 100, 2),
            "benchmark_cagr_pct": round(float((benchmark.iloc[-1] / initial_capital) ** (1 / years) - 1) * 100, 2),
            "benchmark_max_drawdown_pct": round(float(bench_drawdown), 2),
            "rebalances": len(rebalances),
            "avg_turnover": round(float(np.mean([r["turnover"] for r in rebalances])), 3),
        },
        "equity": [
            {"date": d.strftime("%Y-%m-%d"), "equity": round(float(v), 2)} for d, v in equity.items()
        ],
        "benchmark": [
            {"date": d.strftime("%Y-%m-%d"), "equity": round(float(v), 2)} for d, v in benchmark.items()
        ],
        "rebalances": rebalances[-12:],
        "symbols": len(closes.columns),
    }

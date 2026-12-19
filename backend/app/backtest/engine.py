from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.backtest.costs import CostModel
from app.strategies.baseline import crossover_signals

TRADING_DAYS = 252


@dataclass(frozen=True)
class StrategyParams:
    fast: int = 20
    slow: int = 50
    target_pct: float = 4.0
    stop_pct: float = 2.0
    time_limit_days: int = 10
    exit_on_sell: bool = True


def _close_trade(position: dict, date, raw_price: float, reason: str, costs: CostModel) -> tuple[dict, float]:
    fill = raw_price * (1 - costs.slippage_pct / 100)
    proceeds = position["units"] * fill
    fee = proceeds * costs.side_cost_pct("sell") / 100
    net = proceeds - fee
    pnl = net - position["cost_basis"]
    trade = {
        "entry_date": position["entry_date"].strftime("%Y-%m-%d"),
        "exit_date": date.strftime("%Y-%m-%d"),
        "entry_price": round(position["entry_fill"], 2),
        "exit_price": round(fill, 2),
        "units": round(position["units"], 6),
        "pnl": round(pnl, 2),
        "return_pct": round(pnl / position["cost_basis"] * 100, 3),
        "reason": reason,
        "fees": round(position["entry_fee"] + fee, 2),
    }
    return trade, net


def compute_metrics(equity: pd.Series, trades: list[dict], candles: pd.DataFrame, initial_capital: float) -> dict:
    final = float(equity.iloc[-1])
    years = max((candles["date"].iloc[-1] - candles["date"].iloc[0]).days / 365.25, 1e-9)
    total_return = (final / initial_capital - 1) * 100
    cagr = ((final / initial_capital) ** (1 / years) - 1) * 100 if final > 0 else -100.0
    drawdown = (equity / equity.cummax() - 1) * 100
    underwater = (drawdown < 0).to_numpy()
    longest = run = 0
    for flag in underwater:
        run = run + 1 if flag else 0
        longest = max(longest, run)
    streak = worst_streak = 0
    for t in trades:
        streak = streak + 1 if t["pnl"] <= 0 else 0
        worst_streak = max(worst_streak, streak)
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [t["pnl"] for t in trades if t["pnl"] <= 0]
    gross_loss = abs(sum(losses))
    buy_hold = (candles["close"].iloc[-1] / candles["close"].iloc[0] - 1) * 100
    daily = equity.pct_change().dropna()
    spread = float(daily.std())
    sharpe = round(float(daily.mean()) / spread * np.sqrt(TRADING_DAYS), 2) if spread > 0 else None
    downside = float(np.sqrt((np.minimum(daily, 0.0) ** 2).mean())) if len(daily) else 0.0
    sortino = round(float(daily.mean()) / downside * np.sqrt(TRADING_DAYS), 2) if downside > 0 else None
    max_dd = float(drawdown.min())
    calmar = round(cagr / abs(max_dd), 2) if max_dd < 0 else None
    dates = pd.to_datetime(candles["date"]).dt.strftime("%Y-%m-%d").to_numpy()
    held = np.zeros(len(dates), dtype=bool)
    for t in trades:
        held |= (dates >= t["entry_date"]) & (dates < t["exit_date"])
    exposure = round(float(held.mean()) * 100, 2) if len(dates) else 0.0
    payoff = round((sum(wins) / len(wins)) / (gross_loss / len(losses)), 2) if wins and gross_loss > 0 else None
    holding = [(pd.Timestamp(t["exit_date"]) - pd.Timestamp(t["entry_date"])).days for t in trades]
    avg_holding = round(float(np.mean(holding)), 2) if holding else None
    return {
        "final_equity": round(final, 2),
        "total_return_pct": round(total_return, 2),
        "cagr_pct": round(cagr, 2),
        "max_drawdown_pct": round(float(drawdown.min()), 2),
        "max_drawdown_days": longest,
        "trades": len(trades),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 2) if trades else 0.0,
        "avg_trade_pct": round(float(np.mean([t["return_pct"] for t in trades])), 3) if trades else 0.0,
        "profit_factor": round(sum(wins) / gross_loss, 2) if gross_loss > 0 else None,
        "total_fees": round(sum(t["fees"] for t in trades), 2),
        "buy_hold_return_pct": round(float(buy_hold), 2),
        "excess_vs_buy_hold_pct": round(float(total_return - buy_hold), 2),
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "calmar_ratio": calmar,
        "exposure_pct": exposure,
        "max_consecutive_losses": worst_streak,
        "payoff_ratio": payoff,
        "avg_holding_days": avg_holding,
    }


def run_backtest(
    candles: pd.DataFrame,
    params: StrategyParams,
    costs: CostModel | None = None,
    initial_capital: float = 100000.0,
    signals: pd.DataFrame | None = None,
) -> dict:
    if len(candles) < 2:
        raise ValueError("Not enough candles to backtest")
    costs = costs or CostModel()
    frame = candles.reset_index(drop=True)
    if signals is None:
        signals = crossover_signals(frame["close"], params.fast, params.slow)
    signals = signals.reset_index(drop=True)

    cash = initial_capital
    position: dict | None = None
    pending_buy = False
    pending_sell = False
    trades: list[dict] = []
    equity: list[float] = []

    for i in range(len(frame)):
        date = frame["date"].iloc[i]
        open_, high, low, close = (float(frame[c].iloc[i]) for c in ("open", "high", "low", "close"))

        if position is None and pending_buy:
            fill = open_ * (1 + costs.slippage_pct / 100)
            unit_cost = fill * (1 + costs.side_cost_pct("buy") / 100)
            units = cash / unit_cost
            fee = units * fill * costs.side_cost_pct("buy") / 100
            position = {
                "entry_idx": i,
                "entry_date": date,
                "entry_fill": fill,
                "units": units,
                "entry_fee": fee,
                "cost_basis": units * fill + fee,
                "raw_entry": open_,
            }
            cash -= position["cost_basis"]
        pending_buy = False

        if position is not None:
            exit_price = None
            reason = None
            if pending_sell and params.exit_on_sell and position["entry_idx"] < i:
                exit_price, reason = open_, "signal"
            else:
                stop = position["raw_entry"] * (1 - params.stop_pct / 100)
                target = position["raw_entry"] * (1 + params.target_pct / 100)
                if low <= stop:
                    exit_price, reason = min(open_, stop), "stop"
                elif high >= target:
                    exit_price, reason = max(open_, target), "target"
                elif i - position["entry_idx"] >= params.time_limit_days:
                    exit_price, reason = close, "time"
            if exit_price is not None:
                trade, net = _close_trade(position, date, exit_price, reason, costs)
                trades.append(trade)
                cash += net
                position = None
        pending_sell = False

        if position is None:
            pending_buy = bool(signals["buy"].iloc[i])
        elif params.exit_on_sell:
            pending_sell = bool(signals["sell"].iloc[i])

        holding = position["units"] * close if position is not None else 0.0
        equity.append(cash + holding)

    if position is not None:
        trade, net = _close_trade(position, frame["date"].iloc[-1], float(frame["close"].iloc[-1]), "end", costs)
        trades.append(trade)
        cash += net
        equity[-1] = cash

    equity_series = pd.Series(equity)
    return {
        "metrics": compute_metrics(equity_series, trades, frame, initial_capital),
        "trades": trades,
        "equity": [
            {"date": d.strftime("%Y-%m-%d"), "equity": round(v, 2)}
            for d, v in zip(frame["date"], equity)
        ],
        "params": {
            "fast": params.fast,
            "slow": params.slow,
            "target_pct": params.target_pct,
            "stop_pct": params.stop_pct,
            "time_limit_days": params.time_limit_days,
            "exit_on_sell": params.exit_on_sell,
        },
        "round_trip_cost_pct": round(costs.round_trip_pct(), 4),
    }

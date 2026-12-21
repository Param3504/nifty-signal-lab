from datetime import datetime, timezone

import pandas as pd

from app.backtest.engine import StrategyParams
from app.data.quality import completed_candles
from app.strategies.baseline import crossover_signals


def build_tip(
    symbol: str,
    candles: pd.DataFrame,
    params: StrategyParams,
    now: datetime | None = None,
) -> dict | None:
    frame = completed_candles(candles, now).reset_index(drop=True)
    if len(frame) < params.slow + 2:
        return None
    signals = crossover_signals(frame["close"], params.fast, params.slow)
    last = frame.iloc[-1]
    close = float(last["close"])
    signal_date = last["date"].strftime("%Y-%m-%d")
    issued_at = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")

    if bool(signals["buy"].iloc[-1]):
        return {
            "symbol": symbol,
            "side": "buy",
            "issued_at": issued_at,
            "signal_date": signal_date,
            "entry_low": round(close * 0.998, 2),
            "entry_high": round(close * 1.002, 2),
            "target": round(close * (1 + params.target_pct / 100), 2),
            "stop": round(close * (1 - params.stop_pct / 100), 2),
            "time_limit_days": params.time_limit_days,
            "rationale": (
                f"{params.fast}-day average crossed above the {params.slow}-day average "
                f"on {signal_date}; close {close:.2f}."
            ),
        }
    if bool(signals["sell"].iloc[-1]):
        return {
            "symbol": symbol,
            "side": "sell",
            "issued_at": issued_at,
            "signal_date": signal_date,
            "entry_low": None,
            "entry_high": None,
            "target": None,
            "stop": None,
            "time_limit_days": None,
            "rationale": (
                f"{params.fast}-day average crossed below the {params.slow}-day average "
                f"on {signal_date}; close {close:.2f}. Exit any long position."
            ),
        }
    return None

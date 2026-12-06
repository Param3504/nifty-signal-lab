import numpy as np
import pandas as pd


def triple_barrier_labels(
    candles: pd.DataFrame,
    target_pct: float,
    stop_pct: float,
    time_limit_days: int,
) -> pd.Series:
    open_ = candles["open"].to_numpy(dtype=float)
    high = candles["high"].to_numpy(dtype=float)
    low = candles["low"].to_numpy(dtype=float)
    size = len(candles)
    labels = np.full(size, np.nan)

    for i in range(size - 1):
        entry_index = i + 1
        last_index = entry_index + time_limit_days
        if last_index >= size:
            continue
        entry = open_[entry_index]
        stop = entry * (1 - stop_pct / 100)
        target = entry * (1 + target_pct / 100)
        outcome = 0.0
        for j in range(entry_index, last_index + 1):
            if low[j] <= stop:
                break
            if high[j] >= target:
                outcome = 1.0
                break
        labels[i] = outcome

    return pd.Series(labels, index=candles.index)

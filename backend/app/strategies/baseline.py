import pandas as pd


def crossover_signals(close: pd.Series, fast: int, slow: int) -> pd.DataFrame:
    if fast >= slow:
        raise ValueError("fast must be smaller than slow")
    fast_average = close.rolling(fast).mean()
    slow_average = close.rolling(slow).mean()
    valid = slow_average.notna()
    above = (fast_average > slow_average) & valid
    previous_above = above.shift(1, fill_value=False)
    previous_valid = valid.shift(1, fill_value=False)
    buy = above & ~previous_above & previous_valid
    sell = valid & ~above & previous_above & previous_valid
    return pd.DataFrame({"buy": buy, "sell": sell})

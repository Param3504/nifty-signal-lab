import numpy as np
import pandas as pd

FEATURE_COLUMNS = [
    "body_pct",
    "body_ratio",
    "upper_wick",
    "lower_wick",
    "range_pct",
    "gap_pct",
    "ret_1",
    "ret_5",
    "ret_20",
    "atr_pct",
    "vol_20",
    "dist_sma20",
    "dist_sma50",
    "volume_ratio",
    "dist_sma200",
    "sma50_slope",
    "ret_60",
    "drawdown_252",
    "hammer",
    "doji",
    "bull_engulf",
    "bear_engulf",
]

PATTERN_COLUMNS = ["hammer", "doji", "bull_engulf", "bear_engulf"]
VIX_COLUMNS = ["vix", "vix_chg_5", "vix_rank_252"]


def build_features(candles: pd.DataFrame, vix: pd.DataFrame | None = None) -> pd.DataFrame:
    open_ = candles["open"].astype(float)
    high = candles["high"].astype(float)
    low = candles["low"].astype(float)
    close = candles["close"].astype(float)
    volume = candles["volume"].astype(float)

    candle_range = (high - low).replace(0, np.nan)
    body = close - open_
    previous_close = close.shift(1)
    previous_open = open_.shift(1)
    previous_body = body.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()], axis=1
    ).max(axis=1)
    volume_mean = volume.rolling(20).mean()

    out = pd.DataFrame(index=candles.index)
    out["body_pct"] = body / open_ * 100
    out["body_ratio"] = body.abs() / candle_range
    out["upper_wick"] = (high - np.maximum(open_, close)) / candle_range
    out["lower_wick"] = (np.minimum(open_, close) - low) / candle_range
    out["range_pct"] = (high - low) / close * 100
    out["gap_pct"] = (open_ / previous_close - 1) * 100
    for days in (1, 5, 20):
        out[f"ret_{days}"] = close.pct_change(days) * 100
    out["atr_pct"] = true_range.rolling(14).mean() / close * 100
    out["vol_20"] = close.pct_change().rolling(20).std() * 100
    out["dist_sma20"] = (close / close.rolling(20).mean() - 1) * 100
    out["dist_sma50"] = (close / close.rolling(50).mean() - 1) * 100
    out["volume_ratio"] = (volume / volume_mean).where(volume_mean > 0)
    sma50 = close.rolling(50).mean()
    out["dist_sma200"] = (close / close.rolling(200).mean() - 1) * 100
    out["sma50_slope"] = (sma50 / sma50.shift(10) - 1) * 100
    out["ret_60"] = close.pct_change(60) * 100
    out["drawdown_252"] = (close / close.rolling(252, min_periods=60).max() - 1) * 100

    out["hammer"] = (
        (out["lower_wick"] >= 0.6) & (out["body_ratio"] <= 0.3) & (out["upper_wick"] <= 0.1)
    ).astype(int)
    out["doji"] = (out["body_ratio"] <= 0.1).astype(int)
    out["bull_engulf"] = (
        (body > 0) & (previous_body < 0) & (close >= previous_open) & (open_ <= previous_close)
    ).astype(int)
    out["bear_engulf"] = (
        (body < 0) & (previous_body > 0) & (close <= previous_open) & (open_ >= previous_close)
    ).astype(int)
    if vix is None:
        return out[FEATURE_COLUMNS]
    level = (
        vix.assign(date=pd.to_datetime(vix["date"]).dt.normalize())
        .drop_duplicates("date")
        .set_index("date")["close"]
        .astype(float)
        .reindex(pd.to_datetime(candles["date"]).dt.normalize())
        .ffill()
        .reset_index(drop=True)
    )
    level.index = candles.index
    out["vix"] = level
    out["vix_chg_5"] = level.pct_change(5) * 100
    out["vix_rank_252"] = level.rolling(252, min_periods=60).rank(pct=True)
    return out[FEATURE_COLUMNS + VIX_COLUMNS]

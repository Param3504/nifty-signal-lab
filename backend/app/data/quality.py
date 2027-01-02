from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

import pandas as pd

MAX_GAP_DAYS = 5
MAX_DAILY_MOVE_PCT = 15.0
MAX_DAILY_RANGE_PCT = 20.0
MAX_OVERNIGHT_GAP_PCT = 15.0
MAX_FLAT_CLOSES = 5
MIN_REVERSAL_PCT = 8.0
VOLUME_SPIKE_MULTIPLE = 20.0
VOLUME_SPIKE_WINDOW = 20
VOLUME_DROP_FRACTION = 0.05
IST = ZoneInfo("Asia/Kolkata")
CANDLE_FINAL = time(15, 45)


def completed_candles(candles: pd.DataFrame, now: datetime | None = None) -> pd.DataFrame:
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    if candles.empty or local.time() >= CANDLE_FINAL:
        return candles
    return candles[candles["date"].dt.date != local.date()]


def check_candles(candles: pd.DataFrame, now: datetime | None = None) -> dict:
    if candles.empty:
        return {"rows": 0, "ok": True, "issues": {}}
    dates = candles["date"]
    prices = candles[["open", "high", "low", "close"]]
    high_floor = candles[["open", "close", "low"]].max(axis=1)
    low_ceiling = candles[["open", "close", "high"]].min(axis=1)
    moves = candles["close"].pct_change().abs() * 100
    overnight = (candles["open"] / candles["close"].shift() - 1).abs() * 100
    ranges = (candles["high"] - candles["low"]) / candles["low"] * 100
    gaps = dates.diff().dt.days
    today = pd.Timestamp((now or datetime.now(timezone.utc)).astimezone(IST).date())
    close = candles["close"]
    fields = ["open", "high", "low", "close", "volume"]
    repeated = (candles[fields] == candles[fields].shift()).all(axis=1)
    volume_base = candles["volume"].shift().rolling(VOLUME_SPIKE_WINDOW).median()
    spikes = (volume_base > 0) & (candles["volume"] > volume_base * VOLUME_SPIKE_MULTIPLE)
    drops = (volume_base > 0) & (candles["volume"] > 0) & (candles["volume"] < volume_base * VOLUME_DROP_FRACTION)
    infinite = (candles[fields].abs() == float("inf")).any(axis=1)
    step = close.pct_change() * 100
    reversals = (step.abs() > MIN_REVERSAL_PCT) & (step.shift(-1).abs() > MIN_REVERSAL_PCT) & (step * step.shift(-1) < 0)
    flat_run = close.groupby((close != close.shift()).cumsum()).cumcount() + 1

    def stamps(mask: pd.Series) -> list[str]:
        return [value.strftime("%Y-%m-%d") for value in dates[mask]]

    issues = {
        "missing_values": stamps(candles[["open", "high", "low", "close", "volume"]].isna().any(axis=1)),
        "infinite_values": stamps(infinite),
        "duplicate_dates": stamps(dates.duplicated()),
        "unsorted_dates": stamps(dates.diff().dt.days < 0),
        "future_dates": stamps(dates > today),
        "intraday_timestamps": stamps(dates != dates.dt.normalize()),
        "weekend_dates": stamps(dates.dt.dayofweek >= 5),
        "non_positive_prices": stamps((prices <= 0).any(axis=1)),
        "high_below_body": stamps(candles["high"] < high_floor),
        "low_above_body": stamps(candles["low"] > low_ceiling),
        "negative_volume": stamps(candles["volume"] < 0),
        "zero_volume": stamps(candles["volume"] == 0),
        "zero_range": stamps(candles["high"] == candles["low"]),
        "volume_spikes": stamps(spikes),
        "volume_drops": stamps(drops),
        "large_gaps": stamps(gaps > MAX_GAP_DAYS),
        "repeated_candles": stamps(repeated),
        "flat_closes": stamps(flat_run >= MAX_FLAT_CLOSES),
        "close_reversals": stamps(reversals),
        "extreme_moves": stamps(moves > MAX_DAILY_MOVE_PCT),
        "extreme_ranges": stamps(ranges > MAX_DAILY_RANGE_PCT),
        "extreme_overnight_gaps": stamps(overnight > MAX_OVERNIGHT_GAP_PCT),
    }
    issues = {name: found for name, found in issues.items() if found}
    return {"rows": len(candles), "ok": not issues, "issues": issues}

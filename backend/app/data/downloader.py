from pathlib import Path

import pandas as pd

COLUMNS = ["date", "open", "high", "low", "close", "volume"]
PRICE_COLUMNS = ["open", "high", "low", "close"]
ALIASES = {
    "shares traded": "volume",
    "total traded quantity": "volume",
    "ttl_trd_qnty": "volume",
}


def normalize(raw: pd.DataFrame) -> pd.DataFrame:
    frame = raw.copy()
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    frame = frame.rename(columns=ALIASES)
    if "volume" not in frame.columns:
        frame["volume"] = 0.0
    missing = [column for column in COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    frame = frame[COLUMNS].copy()
    frame["date"] = pd.to_datetime(frame["date"], format="mixed", dayfirst=True)
    for column in COLUMNS[1:]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=PRICE_COLUMNS)
    frame["volume"] = frame["volume"].fillna(0.0)
    frame = frame.drop_duplicates(subset="date").sort_values("date")
    return frame.reset_index(drop=True)


def fetch_yahoo(symbol: str, start: str) -> pd.DataFrame:
    import yfinance as yf

    raw = yf.download(symbol, start=start, auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        raise ValueError(f"No data returned for {symbol}")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw.index = pd.DatetimeIndex(raw.index).tz_localize(None)
    raw.index.name = "date"
    return normalize(raw.reset_index())


def read_csv(path: str | Path) -> pd.DataFrame:
    return normalize(pd.read_csv(path))

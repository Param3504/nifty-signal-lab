import sqlite3
from contextlib import contextmanager
from typing import Iterator

import pandas as pd

from app.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS candles (
    symbol TEXT NOT NULL,
    date TEXT NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    PRIMARY KEY (symbol, date)
);

CREATE TABLE IF NOT EXISTS tips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    signal_date TEXT NOT NULL,
    entry_low REAL,
    entry_high REAL,
    target REAL,
    stop REAL,
    time_limit_days INTEGER,
    rationale TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS tips_unique ON tips (symbol, side, signal_date);
"""

TIP_COLUMNS = (
    "symbol",
    "side",
    "issued_at",
    "signal_date",
    "entry_low",
    "entry_high",
    "target",
    "stop",
    "time_limit_days",
    "rationale",
)


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def upsert_candles(conn: sqlite3.Connection, symbol: str, candles: pd.DataFrame) -> int:
    rows = [
        (
            symbol,
            row.date.strftime("%Y-%m-%d"),
            float(row.open),
            float(row.high),
            float(row.low),
            float(row.close),
            float(row.volume),
        )
        for row in candles.itertuples(index=False)
    ]
    conn.executemany("INSERT OR REPLACE INTO candles VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def load_candles(conn: sqlite3.Connection, symbol: str) -> pd.DataFrame:
    frame = pd.read_sql_query(
        "SELECT date, open, high, low, close, volume FROM candles WHERE symbol = ? ORDER BY date",
        conn,
        params=(symbol,),
    )
    frame["date"] = pd.to_datetime(frame["date"])
    return frame


def list_symbols(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT symbol, COUNT(*) AS candles, MIN(date) AS first_date, MAX(date) AS last_date "
        "FROM candles GROUP BY symbol ORDER BY symbol"
    ).fetchall()
    return [dict(row) for row in rows]


def insert_tip(conn: sqlite3.Connection, tip: dict) -> int | None:
    placeholders = ", ".join("?" for _ in TIP_COLUMNS)
    cursor = conn.execute(
        f"INSERT OR IGNORE INTO tips ({', '.join(TIP_COLUMNS)}) VALUES ({placeholders})",
        tuple(tip.get(column) for column in TIP_COLUMNS),
    )
    return cursor.lastrowid if cursor.rowcount else None


def list_tips(conn: sqlite3.Connection, limit: int = 100) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM tips ORDER BY signal_date DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]

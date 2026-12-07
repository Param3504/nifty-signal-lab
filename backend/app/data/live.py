import threading
import time
from datetime import datetime, time as clock
from zoneinfo import ZoneInfo

import pandas as pd

from app.config import DEFAULT_SYMBOL
from app.data import angel, store

IST = ZoneInfo("Asia/Kolkata")
OPEN = clock(9, 15)
CLOSE = clock(15, 30)
INDEX_NAMES = {"^NSEI": "Nifty 50"}
PRICE_SECONDS = 20
CANDLE_SECONDS = 300


def market_open(now: datetime) -> bool:
    local = now.astimezone(IST)
    return local.weekday() < 5 and OPEN <= local.time() <= CLOSE


class LiveFeed:
    def __init__(self, symbol: str = DEFAULT_SYMBOL):
        self.symbol = symbol
        self.client = None
        self.price: float | None = None
        self.price_time: str | None = None
        self.message = "Waiting for first update"
        self.last_candle_sync: str | None = None
        self.running = False
        self._lock = threading.Lock()

    def _session(self):
        if self.client is None:
            self.client = angel.login()
        return self.client

    def poll_price(self) -> None:
        exchange, token = angel.INDEX_TOKENS[self.symbol]
        try:
            response = self._session().ltpData(exchange, INDEX_NAMES.get(self.symbol, self.symbol), token)
            if not isinstance(response, dict) or not response.get("status"):
                raise angel.AngelError((response or {}).get("message") or "No price returned")
            with self._lock:
                self.price = float(response["data"]["ltp"])
                self.price_time = datetime.now(IST).strftime("%H:%M:%S")
                self.message = "Live"
        except Exception as error:
            self.client = None
            with self._lock:
                self.message = f"Price update failed: {error}"

    def sync_candles(self) -> None:
        try:
            with store.connect() as conn:
                stored = store.load_candles(conn, self.symbol)
            if stored.empty:
                return
            since = (stored["date"].iloc[-1] - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
            candles = angel.fetch_daily(self.symbol, since, client=self._session(), pause_seconds=0)
            with store.connect() as conn:
                store.upsert_candles(conn, self.symbol, candles)
            with self._lock:
                self.last_candle_sync = datetime.now(IST).strftime("%H:%M:%S")
        except Exception as error:
            self.client = None
            with self._lock:
                self.message = f"Candle update failed: {error}"

    def snapshot(self) -> dict:
        with store.connect() as conn:
            stored = store.load_candles(conn, self.symbol)
        closes = stored["close"].tolist()[-2:] if not stored.empty else []
        with self._lock:
            return {
                "symbol": self.symbol,
                "price": self.price,
                "price_time": self.price_time,
                "market_open": market_open(datetime.now(IST)),
                "last_close": closes[-1] if closes else None,
                "last_close_date": stored["date"].iloc[-1].strftime("%Y-%m-%d") if not stored.empty else None,
                "prev_close": closes[-2] if len(closes) == 2 else None,
                "last_candle_sync": self.last_candle_sync,
                "message": self.message,
            }

    def run(self) -> None:
        self.running = True
        last_candles = 0.0
        closed_sync_day = None
        self.poll_price()
        self.sync_candles()
        while True:
            now = datetime.now(IST)
            if market_open(now):
                self.poll_price()
                if time.time() - last_candles >= CANDLE_SECONDS:
                    self.sync_candles()
                    last_candles = time.time()
                time.sleep(PRICE_SECONDS)
                continue
            if now.weekday() < 5 and now.time() > clock(15, 45) and closed_sync_day != now.date():
                self.sync_candles()
                closed_sync_day = now.date()
            time.sleep(60)

    def start(self) -> None:
        if not self.running:
            threading.Thread(target=self.run, daemon=True).start()

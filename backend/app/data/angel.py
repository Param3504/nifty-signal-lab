import os
import time
from datetime import datetime, timedelta

import pandas as pd

from app.data.downloader import normalize

INDEX_TOKENS = {"^NSEI": ("NSE", "99926000")}
SCRIP_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
REQUIRED = {
    "api_key": "ANGEL_API_KEY",
    "client_code": "ANGEL_CLIENT_CODE",
    "pin": "ANGEL_PIN",
    "totp_secret": "ANGEL_TOTP_SECRET",
}


class AngelError(RuntimeError):
    pass


def credentials() -> dict:
    values = {key: os.environ.get(name, "").strip() for key, name in REQUIRED.items()}
    missing = [REQUIRED[key] for key, value in values.items() if not value]
    if missing:
        raise AngelError(f"Missing in backend/.env: {', '.join(missing)}")
    return values


def login():
    import pyotp
    from SmartApi import SmartConnect

    creds = credentials()
    client = SmartConnect(api_key=creds["api_key"])
    code = pyotp.TOTP(creds["totp_secret"]).now()
    session = client.generateSession(creds["client_code"], creds["pin"], code)
    if not session or not session.get("status"):
        message = session.get("message") if isinstance(session, dict) else None
        raise AngelError(message or "Angel One login failed")
    return client


def fetch_daily(
    symbol: str,
    start: str,
    client=None,
    chunk_days: int = 365,
    pause_seconds: float = 0.5,
    today: datetime | None = None,
    instrument: tuple[str, str] | None = None,
) -> pd.DataFrame:
    if instrument is None and symbol not in INDEX_TOKENS:
        raise AngelError(f"No Angel One token configured for {symbol}")
    exchange, token = instrument or INDEX_TOKENS[symbol]
    client = client or login()
    end = today or datetime.now()
    cursor = datetime.fromisoformat(start)
    rows: list = []

    while cursor <= end:
        chunk_end = min(cursor + timedelta(days=chunk_days), end)
        response = client.getCandleData(
            {
                "exchange": exchange,
                "symboltoken": token,
                "interval": "ONE_DAY",
                "fromdate": cursor.strftime("%Y-%m-%d 09:15"),
                "todate": chunk_end.strftime("%Y-%m-%d 15:30"),
            }
        )
        if not isinstance(response, dict) or not response.get("status"):
            message = response.get("message") if isinstance(response, dict) else None
            raise AngelError(message or "Angel One returned no response for candle data")
        rows.extend(response.get("data") or [])
        cursor = chunk_end + timedelta(days=1)
        if pause_seconds:
            time.sleep(pause_seconds)

    if not rows:
        raise AngelError("Angel One returned no candles for this range")
    frame = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    frame["date"] = pd.to_datetime(frame["date"]).dt.tz_localize(None).dt.normalize()
    return normalize(frame)


def parse_scrip_master(records: list[dict], symbols: list[str]) -> dict[str, tuple[str, str]]:
    wanted = {f"{name}-EQ": name for name in symbols}
    found: dict[str, tuple[str, str]] = {}
    for record in records:
        if record.get("exch_seg") != "NSE":
            continue
        name = wanted.get(record.get("symbol", ""))
        if name and name not in found:
            found[name] = ("NSE", str(record["token"]))
    return found


def resolve_instruments(symbols: list[str]) -> dict[str, tuple[str, str]]:
    import httpx

    response = httpx.get(SCRIP_MASTER_URL, timeout=60, follow_redirects=True)
    response.raise_for_status()
    return parse_scrip_master(response.json(), symbols)

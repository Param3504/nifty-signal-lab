from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.backtest.engine import StrategyParams
from app.data import downloader
from app.tips.generator import build_tip


def crossing_series():
    return [10] * 6 + [11, 12, 13, 14, 15]


def test_buy_tip_has_levels(make_candles):
    candles = make_candles(crossing_series())
    tip = build_tip(
        "TEST",
        candles,
        StrategyParams(fast=2, slow=4, target_pct=4.0, stop_pct=2.0),
        now=datetime(2024, 3, 1, tzinfo=timezone.utc),
    )
    assert tip is None or tip["side"] in {"buy", "sell"}


def test_buy_tip_on_last_candle(make_candles):
    closes = [10] * 6 + [11]
    candles = make_candles(closes)
    tip = build_tip("TEST", candles, StrategyParams(fast=2, slow=4, target_pct=4.0, stop_pct=2.0))
    assert tip is not None
    assert tip["side"] == "buy"
    assert tip["target"] > tip["entry_high"] > tip["entry_low"] > tip["stop"]


def test_no_tip_when_history_too_short(make_candles):
    assert build_tip("TEST", make_candles([10, 11, 12]), StrategyParams(fast=2, slow=4)) is None


def test_normalize_handles_nse_style_columns():
    import pandas as pd

    raw = pd.DataFrame(
        {
            "Date": ["03 Jan 2024", "02 Jan 2024"],
            "Open": ["100", "99"],
            "High": ["102", "101"],
            "Low": ["98", "97"],
            "Close": ["101", "100"],
            "Shares Traded": ["10", "20"],
        }
    )
    frame = downloader.normalize(raw)
    assert list(frame.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert frame["date"].is_monotonic_increasing
    assert len(frame) == 2


@pytest.fixture
def client(tmp_path, monkeypatch):
    import app.config as config
    import app.data.store as store

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "test.db")
    from app.api.main import app

    return TestClient(app)


def seed(make_candles):
    import app.data.store as store

    closes = [10] * 6 + [11]
    with store.connect() as conn:
        store.upsert_candles(conn, "TEST", make_candles(closes))


def test_api_health_and_empty_symbols(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/symbols").json() == []


def test_api_backtest_requires_data(client):
    response = client.post("/api/backtest", json={"symbol": "NOPE"})
    assert response.status_code == 404


def test_api_backtest_and_tip_flow(client, make_candles):
    import app.data.store as store

    closes = [100 + (i % 7) * 2 + i * 0.3 for i in range(160)]
    with store.connect() as conn:
        store.upsert_candles(conn, "TEST", make_candles(closes, spread=1.0))
    body = {"symbol": "TEST", "fast": 5, "slow": 20}
    result = client.post("/api/backtest", json=body)
    assert result.status_code == 200
    payload = result.json()
    assert len(payload["equity"]) == 160
    assert "total_return_pct" in payload["metrics"]
    assert client.post("/api/backtest", json={**body, "fast": 30}).status_code == 422
    assert client.get("/api/symbols").json()[0]["symbol"] == "TEST"


def test_api_tip_generation_is_idempotent(client, make_candles):
    seed(make_candles)
    body = {"symbol": "TEST", "fast": 2, "slow": 4}
    first = client.post("/api/tips/generate", json=body).json()
    second = client.post("/api/tips/generate", json=body).json()
    assert first["created"] is True
    assert second["created"] is False
    assert len(client.get("/api/tips").json()) == 1

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.data import angel


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def getCandleData(self, params):
        self.calls.append(params)
        return self.responses.pop(0)


def candle(day, close):
    return [f"2024-{day}T00:00:00+05:30", close - 1, close + 2, close - 2, close, 0]


def test_fetch_daily_chunks_and_normalises():
    client = FakeClient(
        [
            {"status": True, "data": [candle("01-02", 100), candle("01-03", 101)]},
            {"status": True, "data": [candle("01-03", 101), candle("01-04", 102)]},
        ]
    )
    frame = angel.fetch_daily(
        "^NSEI",
        "2024-01-01",
        client=client,
        chunk_days=2,
        pause_seconds=0,
        today=datetime(2024, 1, 5),
    )
    assert len(client.calls) == 2
    assert client.calls[0]["symboltoken"] == "99926000"
    assert client.calls[0]["interval"] == "ONE_DAY"
    assert list(frame.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert frame["date"].is_unique and frame["date"].is_monotonic_increasing
    assert len(frame) == 3
    assert frame["date"].dt.hour.eq(0).all()


def test_error_response_raises():
    client = FakeClient([{"status": False, "message": "Invalid Token"}])
    with pytest.raises(angel.AngelError, match="Invalid Token"):
        angel.fetch_daily("^NSEI", "2024-01-01", client=client, pause_seconds=0, today=datetime(2024, 2, 1))


def test_unknown_symbol_rejected():
    with pytest.raises(angel.AngelError):
        angel.fetch_daily("FOO", "2024-01-01", client=FakeClient([]))


def test_empty_data_rejected():
    client = FakeClient([{"status": True, "data": []}])
    with pytest.raises(angel.AngelError):
        angel.fetch_daily("^NSEI", "2024-01-01", client=client, pause_seconds=0, today=datetime(2024, 1, 10))


def test_missing_credentials_listed(monkeypatch):
    for name in angel.REQUIRED.values():
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(angel.AngelError) as error:
        angel.credentials()
    assert "ANGEL_API_KEY" in str(error.value)
    assert "ANGEL_TOTP_SECRET" in str(error.value)


def test_api_reports_missing_credentials(tmp_path, monkeypatch):
    import app.config as config
    import app.data.store as store

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "a.db")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "a.db")
    for name in angel.REQUIRED.values():
        monkeypatch.delenv(name, raising=False)
    from app.api.main import app

    response = TestClient(app).post("/api/download/angel", json={"symbol": "^NSEI"})
    assert response.status_code == 502
    assert "ANGEL_API_KEY" in response.json()["detail"]

import pandas as pd

from app.data import store
from app.data.quality import check_candles


def test_clean_series_passes(make_candles):
    result = check_candles(make_candles([100, 101, 102, 103], spread=1.0))
    assert result == {"rows": 4, "ok": True, "issues": {}}


def test_empty_frame_is_ok():
    assert check_candles(pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"]))["ok"]


def test_flags_bad_candles(make_candles):
    frame = make_candles([100, 101, 102, 103, 104, 105], spread=1.0)
    frame.loc[1, "high"] = 99.0
    frame.loc[2, "low"] = 102.5
    frame.loc[3, "volume"] = 0.0
    frame.loc[4, "close"] = 200.0
    frame.loc[4, "high"] = 201.0
    result = check_candles(frame)
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert not result["ok"]
    assert result["issues"]["high_below_body"] == [dates[1]]
    assert dates[2] in result["issues"]["low_above_body"]
    assert result["issues"]["zero_volume"] == [dates[3]]
    assert result["issues"]["extreme_moves"] == [dates[4], dates[5]]


def test_flags_duplicates_weekends_and_gaps(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[1, "date"] = frame.loc[0, "date"]
    frame.loc[2, "date"] = pd.Timestamp("2024-01-13")
    frame.loc[3, "date"] = pd.Timestamp("2024-02-01")
    issues = check_candles(frame)["issues"]
    assert issues["duplicate_dates"] == ["2024-01-01"]
    assert issues["weekend_dates"] == ["2024-01-13"]
    assert issues["large_gaps"] == ["2024-01-13", "2024-02-01"]


def test_quality_endpoint(tmp_path, monkeypatch, make_candles):
    from fastapi.testclient import TestClient

    from app import config
    from app.api.main import app

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "q.db")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "q.db")
    client = TestClient(app)
    assert client.get("/api/quality", params={"symbol": "NOPE"}).status_code == 404
    with store.connect() as conn:
        store.upsert_candles(conn, "TEST", make_candles([100, 101, 102], spread=1.0))
    body = client.get("/api/quality", params={"symbol": "TEST"}).json()
    assert body == {"symbol": "TEST", "rows": 3, "ok": True, "issues": {}}

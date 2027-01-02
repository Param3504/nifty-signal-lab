from datetime import datetime

import pandas as pd
import pytest

from app.backtest.engine import StrategyParams
from app.data import store
from app.data.quality import check_candles, completed_candles
from app.tips.generator import build_tip
from app.tips.model_tip import model_tip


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


def test_flags_missing_values(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[1, "close"] = float("nan")
    frame.loc[3, "volume"] = float("nan")
    result = check_candles(frame)
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert not result["ok"]
    assert result["issues"]["missing_values"] == [dates[1], dates[3]]


def test_flags_extreme_intraday_ranges(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[2, "high"] = 130.0
    frame.loc[3, "low"] = 90.0
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["extreme_ranges"] == [dates[2]]
    assert "extreme_ranges" not in check_candles(make_candles([100, 101, 102], spread=1.0))["issues"]


def test_flags_zero_range_candles(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[2, ["open", "high", "low", "close"]] = 102.0
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["zero_range"] == [dates[2]]
    assert "zero_range" not in check_candles(make_candles([100, 101, 102], spread=1.0))["issues"]


def test_flags_future_dates(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    now = datetime.fromisoformat(f"{dates[1]}T20:00:00+05:30")
    assert check_candles(frame, now)["issues"]["future_dates"] == [dates[2], dates[3]]
    assert "future_dates" not in check_candles(frame, datetime.fromisoformat(f"{dates[3]}T09:00:00+05:30"))["issues"]


def test_flags_repeated_candles(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[2, ["open", "high", "low", "close"]] = frame.loc[1, ["open", "high", "low", "close"]].to_numpy()
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["repeated_candles"] == [dates[2]]
    frame.loc[2, "volume"] = 999.0
    assert "repeated_candles" not in check_candles(frame)["issues"]


def test_flags_stuck_closes(make_candles):
    frame = make_candles([100, 101, 101, 101, 101, 101, 101, 102, 102], spread=1.0)
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["flat_closes"] == [dates[5], dates[6]]
    assert "flat_closes" not in check_candles(make_candles([100, 101, 101, 101, 101, 102], spread=1.0))["issues"]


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


@pytest.mark.parametrize(
    "clock, rows",
    [("09:10", 6), ("15:30", 6), ("15:44", 6), ("15:45", 7), ("20:00", 7)],
)
def test_todays_candle_is_used_only_after_it_is_final(make_candles, clock, rows):
    candles = make_candles([10] * 7)
    day = candles["date"].iloc[-1].strftime("%Y-%m-%d")
    now = datetime.fromisoformat(f"{day}T{clock}:00+05:30")
    assert len(completed_candles(candles, now)) == rows


def test_no_tip_from_a_forming_candle(make_candles):
    candles = make_candles([10] * 6 + [11])
    day = candles["date"].iloc[-1].strftime("%Y-%m-%d")
    params = StrategyParams(fast=2, slow=4)
    during = datetime.fromisoformat(f"{day}T11:00:00+05:30")
    after = datetime.fromisoformat(f"{day}T16:00:00+05:30")
    assert build_tip("TEST", candles, params, now=during) is None
    assert build_tip("TEST", candles, params, now=after)["signal_date"] == day


def test_model_tip_skips_a_forming_candle(make_candles):
    candles = make_candles([100 + (i % 9) * 2 + (i % 4) for i in range(420)], spread=2.0)
    last_day = candles["date"].iloc[-1].strftime("%Y-%m-%d")
    previous_day = candles["date"].iloc[-2].strftime("%Y-%m-%d")
    now = datetime.fromisoformat(f"{last_day}T11:00:00+05:30")
    assert model_tip("TEST", candles, StrategyParams(), now=now)["as_of"] == previous_day


def test_flags_extreme_overnight_gaps(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[2, "open"] = 125.0
    frame.loc[3, "open"] = 90.0
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["extreme_overnight_gaps"] == [dates[2]]
    assert "extreme_overnight_gaps" not in check_candles(make_candles([100, 101, 102], spread=1.0))["issues"]


def test_flags_volume_spikes_against_recent_median(make_candles):
    frame = make_candles([100.0 + i % 3 for i in range(30)], spread=1.0)
    frame.loc[25, "volume"] = 50000.0
    frame.loc[3, "volume"] = 50000.0
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["volume_spikes"] == [dates[25]]
    assert "volume_spikes" not in check_candles(make_candles([100.0] * 30, spread=1.0))["issues"]


def test_flags_infinite_values(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[1, "high"] = float("inf")
    frame.loc[3, "volume"] = float("inf")
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["infinite_values"] == [dates[1], dates[3]]
    assert "infinite_values" not in check_candles(make_candles([100, 101, 102], spread=1.0))["issues"]


def test_flags_timestamps_with_a_time_of_day(make_candles):
    frame = make_candles([100, 101, 102, 103], spread=1.0)
    frame.loc[1, "date"] = frame.loc[1, "date"] + pd.Timedelta(hours=9, minutes=15)
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["intraday_timestamps"] == [dates[1]]
    assert "intraday_timestamps" not in check_candles(make_candles([100, 101, 102], spread=1.0))["issues"]


def test_flags_closes_that_jump_and_reverse(make_candles):
    frame = make_candles([100, 101, 102, 103, 104], spread=1.0)
    frame.loc[2, "close"] = 120.0
    frame.loc[2, "high"] = 121.0
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    assert check_candles(frame)["issues"]["close_reversals"] == [dates[2]]
    assert "close_reversals" not in check_candles(make_candles([100, 101, 102], spread=1.0))["issues"]
    trend = make_candles([100, 112, 125, 140], spread=1.0)
    assert "close_reversals" not in check_candles(trend)["issues"]


def test_flags_volume_drops_against_the_recent_median(make_candles):
    frame = make_candles([100 + i for i in range(25)], spread=1.0)
    frame.loc[22, "volume"] = 20.0
    frame.loc[23, "volume"] = 0.0
    dates = frame["date"].dt.strftime("%Y-%m-%d")
    issues = check_candles(frame)["issues"]
    assert issues["volume_drops"] == [dates[22]]
    assert issues["zero_volume"] == [dates[23]]
    assert "volume_drops" not in check_candles(make_candles([100 + i for i in range(25)], spread=1.0))["issues"]

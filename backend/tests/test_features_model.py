import math

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.backtest.engine import StrategyParams
from app.features.candles import FEATURE_COLUMNS, build_features
from app.features.labels import triple_barrier_labels
from app.models.lgbm_walkforward import break_even_threshold, model_walk_forward
from app.backtest.costs import CostModel


def wavy(length):
    return [1000 + 80 * math.sin(i / 9) + 40 * math.sin(i / 3) + i * 0.3 for i in range(length)]


def frame(rows):
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=len(rows)),
            "open": [r[0] for r in rows],
            "high": [r[1] for r in rows],
            "low": [r[2] for r in rows],
            "close": [r[3] for r in rows],
            "volume": [1000.0] * len(rows),
        }
    )


def test_hammer_and_engulfing_are_detected():
    rows = [(100, 101, 99, 99.5)] * 3
    rows.append((98, 98.4, 94, 98.2))
    rows.append((99, 100, 98.5, 99.8))
    rows.append((100, 100.5, 96, 96.5))
    rows.append((95.5, 102, 95, 101))
    features = build_features(frame(rows))
    assert features["hammer"].iloc[3] == 1
    assert features["bull_engulf"].iloc[6] == 1
    assert features["bear_engulf"].iloc[6] == 0


def test_features_never_use_future_candles(make_candles):
    candles = make_candles(wavy(200), spread=3.0)
    full = build_features(candles)
    altered = candles.copy()
    altered.loc[150:, ["open", "high", "low", "close"]] = 5000.0
    changed = build_features(altered)
    pd.testing.assert_frame_equal(full.iloc[:150], changed.iloc[:150])
    assert list(full.columns) == FEATURE_COLUMNS


def test_triple_barrier_labels(make_candles):
    candles = make_candles([100] * 20)
    candles.loc[4, "high"] = 105.0
    candles.loc[10, "low"] = 97.0
    labels = triple_barrier_labels(candles, target_pct=4.0, stop_pct=2.0, time_limit_days=5)
    assert labels.iloc[2] == 1.0
    assert labels.iloc[8] == 0.0
    assert labels.iloc[0] == 1.0 or labels.iloc[0] == 0.0
    assert math.isnan(labels.iloc[-1])
    assert math.isnan(labels.iloc[-6])


def test_stop_wins_when_both_touch_in_labels(make_candles):
    candles = make_candles([100] * 12)
    candles.loc[3, "high"] = 110.0
    candles.loc[3, "low"] = 90.0
    labels = triple_barrier_labels(candles, target_pct=4.0, stop_pct=2.0, time_limit_days=5)
    assert labels.iloc[2] == 0.0


def test_break_even_threshold_rises_with_costs():
    base = StrategyParams()
    cheap = CostModel(stt_pct=0, stamp_duty_buy_pct=0, exchange_pct=0, sebi_pct=0, slippage_pct=0)
    assert break_even_threshold(base, CostModel()) > break_even_threshold(base, cheap)


def test_model_walk_forward_structure(make_candles):
    candles = make_candles(wavy(1300), spread=4.0)
    result = model_walk_forward(
        candles,
        StrategyParams(),
        train_days=500,
        test_days=200,
        costs=CostModel(),
    )
    assert result["fold_count"] == 4
    assert len(result["equity"]) == 800
    assert result["importances"]
    assert abs(sum(i["importance"] for i in result["importances"]) - 1) < 0.05
    for previous, current in zip(result["folds"], result["folds"][1:]):
        assert previous["test_end"] < current["test_start"]


def test_model_rejects_short_history(make_candles):
    with pytest.raises(ValueError):
        model_walk_forward(make_candles(wavy(300)), StrategyParams(), train_days=500, test_days=200)


@pytest.fixture
def client(tmp_path, monkeypatch):
    import app.config as config
    import app.data.store as store

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "m.db")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "m.db")
    from app.api.main import app

    return TestClient(app)


def test_api_candles_and_model(client, make_candles):
    import app.data.store as store

    with store.connect() as conn:
        store.upsert_candles(conn, "TEST", make_candles(wavy(1300), spread=4.0))
    candles = client.get("/api/candles", params={"symbol": "TEST", "limit": 50}).json()
    assert len(candles) == 50
    assert set(candles[0]) == {"date", "open", "high", "low", "close", "patterns"}
    body = {"symbol": "TEST", "train_days": 500, "test_days": 200}
    response = client.post("/api/model/walkforward", json=body)
    assert response.status_code == 200
    assert response.json()["fold_count"] == 4
    assert client.post("/api/model/walkforward", json={**body, "train_days": 1200, "test_days": 600}).status_code == 422
    assert client.get("/api/candles", params={"symbol": "NOPE"}).status_code == 404


def test_vix_features_are_causal(make_candles):
    import pandas as pd

    candles = make_candles(wavy(400))
    vix = pd.DataFrame({"date": candles["date"], "close": [14 + (i % 9) for i in range(len(candles))]})
    full = build_features(candles, vix)
    altered_vix = vix.copy()
    altered_vix.loc[altered_vix.index[-1], "close"] = 99.0
    changed = build_features(candles, altered_vix)
    assert "vix" in full.columns
    pd.testing.assert_frame_equal(full.iloc[:-1], changed.iloc[:-1])


def test_model_tip_shape(make_candles):
    from app.tips.model_tip import model_tip

    tip = model_tip("^NSEI", make_candles(wavy(900)), StrategyParams())
    assert tip["action"] in {"BUY", "NO TRADE"}
    assert 0 <= tip["probability"] <= 1
    assert (tip["target"] is not None) == (tip["action"] == "BUY")

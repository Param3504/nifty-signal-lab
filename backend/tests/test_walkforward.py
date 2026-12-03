import math

import pytest
from fastapi.testclient import TestClient

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams
from app.backtest.walkforward import walk_forward


def wavy(length):
    return [1000 + 80 * math.sin(i / 14) + i * 0.4 for i in range(length)]


def test_folds_are_contiguous_and_never_leak(make_candles):
    candles = make_candles(wavy(900), spread=2.0)
    result = walk_forward(
        candles,
        StrategyParams(),
        train_days=300,
        test_days=100,
        fast_grid=(5, 10),
        slow_grid=(30, 60),
        costs=CostModel(),
    )
    assert result["fold_count"] == 6
    for fold in result["folds"]:
        assert fold["train_end"] < fold["test_start"]
        assert (fold["fast"], fold["slow"]) in {(5, 30), (5, 60), (10, 30), (10, 60)}
    for previous, current in zip(result["folds"], result["folds"][1:]):
        assert previous["test_end"] < current["test_start"]
    assert len(result["equity"]) == 600


def test_equity_chains_across_folds(make_candles):
    candles = make_candles(wavy(900), spread=2.0)
    result = walk_forward(
        candles,
        StrategyParams(),
        train_days=300,
        test_days=100,
        fast_grid=(5,),
        slow_grid=(30,),
    )
    assert result["equity"][0]["equity"] == pytest.approx(100000, rel=0.05)
    assert result["metrics"]["final_equity"] == pytest.approx(result["equity"][-1]["equity"], rel=1e-6)
    assert result["positive_folds"] <= result["fold_count"]


def test_too_little_history_is_rejected(make_candles):
    candles = make_candles(wavy(200))
    with pytest.raises(ValueError):
        walk_forward(candles, StrategyParams(), train_days=300, test_days=100)


def test_grid_with_no_valid_pair_is_rejected(make_candles):
    candles = make_candles(wavy(500))
    with pytest.raises(ValueError):
        walk_forward(
            candles,
            StrategyParams(),
            train_days=300,
            test_days=100,
            fast_grid=(50,),
            slow_grid=(20,),
        )


@pytest.fixture
def client(tmp_path, monkeypatch):
    import app.config as config
    import app.data.store as store

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "wf.db")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "wf.db")
    from app.api.main import app

    return TestClient(app)


def test_api_walkforward(client, make_candles):
    import app.data.store as store

    with store.connect() as conn:
        store.upsert_candles(conn, "TEST", make_candles(wavy(900), spread=2.0))
    body = {
        "symbol": "TEST",
        "train_days": 300,
        "test_days": 100,
        "fast_grid": [5, 10],
        "slow_grid": [30, 60],
    }
    response = client.post("/api/walkforward", json=body)
    assert response.status_code == 200
    payload = response.json()
    assert payload["fold_count"] == 6
    assert payload["symbol"] == "TEST"
    short = client.post("/api/walkforward", json={**body, "train_days": 800, "test_days": 400})
    assert short.status_code == 422

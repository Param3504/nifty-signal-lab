import numpy as np
import pandas as pd
import pytest

from app.portfolio.momentum import backtest_momentum, rank_stocks


def universe(days=700, seed=3):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2020-01-01", periods=days)
    drifts = {"UP": 0.0015, "FLAT": 0.0, "DOWN": -0.001, "UP2": 0.0010}
    data = {
        name: 100 * np.cumprod(1 + drift + rng.normal(0, 0.008, days)) for name, drift in drifts.items()
    }
    return pd.DataFrame(data, index=index)


def test_rank_puts_strong_trend_first():
    table = rank_stocks(universe())
    assert table.iloc[0]["symbol"] in {"UP", "UP2"}
    assert table.iloc[-1]["symbol"] == "DOWN"


def test_rank_needs_history():
    assert rank_stocks(universe(days=100)).empty


def test_backtest_beats_equal_weight_on_clear_trends():
    result = backtest_momentum(universe(), top_n=2)
    metrics = result["metrics"]
    assert metrics["total_return_pct"] > metrics["benchmark_return_pct"]
    assert result["equity"][0]["equity"] > 0
    assert result["rebalances"][-1]["picks"]


def test_backtest_has_no_lookahead_on_picks():
    base = universe()
    altered = base.copy()
    altered.iloc[-1] *= 5
    first = backtest_momentum(base, top_n=2)
    second = backtest_momentum(altered, top_n=2)
    assert first["rebalances"][:-1] == second["rebalances"][:-1]


def test_backtest_needs_history():
    with pytest.raises(ValueError):
        backtest_momentum(universe(days=300))


def test_longterm_endpoint(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import main
    from app.data import store

    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db", raising=False)
    monkeypatch.setenv("NSL_DB_PATH", str(tmp_path / "t.db"))
    client = TestClient(main.app)
    assert client.get("/api/longterm").status_code == 404

import pandas as pd
import pytest


@pytest.fixture
def make_candles():
    def build(closes, spread=0.0):
        dates = pd.bdate_range("2024-01-01", periods=len(closes))
        return pd.DataFrame(
            {
                "date": dates,
                "open": [float(c) for c in closes],
                "high": [float(c) + spread for c in closes],
                "low": [float(c) - spread for c in closes],
                "close": [float(c) for c in closes],
                "volume": [1000.0] * len(closes),
            }
        )

    return build

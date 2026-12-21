from dataclasses import replace
from datetime import datetime

import numpy as np
import pandas as pd

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams
from app.data.quality import completed_candles
from app.features.candles import build_features
from app.features.labels import triple_barrier_labels
from app.models.lgbm_walkforward import MIN_TRAIN_ROWS, WARMUP, _new_model, break_even_threshold


def model_tip(
    symbol: str,
    candles: pd.DataFrame,
    base: StrategyParams,
    threshold: float | None = None,
    costs: CostModel | None = None,
    now: datetime | None = None,
) -> dict:
    costs = costs or CostModel()
    frame = completed_candles(candles, now).reset_index(drop=True)
    if len(frame) < 400:
        raise ValueError("Need at least 400 daily candles for a model tip")
    threshold = threshold if threshold is not None else break_even_threshold(base, costs)
    features = build_features(frame)
    columns = [name for name in features.columns if features[name].notna().any()]
    labels = triple_barrier_labels(frame, base.target_pct, base.stop_pct, base.time_limit_days)
    usable = labels.notna() & (np.arange(len(frame)) >= WARMUP)
    x_train = features[columns][usable]
    y_train = labels[usable].astype(int)
    if len(y_train) < MIN_TRAIN_ROWS or y_train.nunique() < 2:
        raise ValueError("Not enough labelled history to train")

    model = _new_model()
    model.fit(x_train, y_train)
    probability = float(model.predict_proba(features[columns].iloc[[-1]])[:, 1][0])
    last = frame.iloc[-1]
    close = float(last["close"])
    buy = probability >= threshold
    params = replace(base, exit_on_sell=False)
    tip = {
        "symbol": symbol,
        "as_of": last["date"].strftime("%Y-%m-%d"),
        "close": round(close, 2),
        "probability": round(probability, 4),
        "threshold": threshold,
        "base_rate": round(float(y_train.mean()), 4),
        "action": "BUY" if buy else "NO TRADE",
        "entry_low": round(close * 0.998, 2) if buy else None,
        "entry_high": round(close * 1.002, 2) if buy else None,
        "target": round(close * (1 + params.target_pct / 100), 2) if buy else None,
        "stop": round(close * (1 - params.stop_pct / 100), 2) if buy else None,
        "time_limit_days": params.time_limit_days if buy else None,
    }
    return tip

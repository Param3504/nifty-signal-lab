from dataclasses import replace

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, compute_metrics, run_backtest
from app.features.candles import build_features
from app.features.labels import triple_barrier_labels

WARMUP = 60
MIN_TRAIN_ROWS = 150
BREAK_EVEN_MARGIN = 0.05


def break_even_threshold(base: StrategyParams, costs: CostModel) -> float:
    cost = costs.round_trip_pct()
    needed = (base.stop_pct + cost) / (base.target_pct + base.stop_pct)
    return round(min(needed + BREAK_EVEN_MARGIN, 0.95), 4)


def _day(value) -> str:
    return value.strftime("%Y-%m-%d")


def _new_model() -> LGBMClassifier:
    return LGBMClassifier(
        n_estimators=150,
        learning_rate=0.05,
        max_depth=3,
        num_leaves=7,
        min_child_samples=30,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        random_state=7,
        verbose=-1,
    )


def model_walk_forward(
    candles: pd.DataFrame,
    base: StrategyParams,
    train_days: int = 756,
    test_days: int = 252,
    threshold: float | None = None,
    costs: CostModel | None = None,
    initial_capital: float = 100000.0,
    vix: pd.DataFrame | None = None,
    trend_filter: bool = False,
) -> dict:
    costs = costs or CostModel()
    frame = candles.reset_index(drop=True)
    if len(frame) < train_days + test_days:
        raise ValueError("Not enough history for one train and test fold")
    if train_days <= WARMUP + base.time_limit_days + MIN_TRAIN_ROWS // 3:
        raise ValueError("Training window is too short for the model")

    threshold = threshold if threshold is not None else break_even_threshold(base, costs)
    features = build_features(frame, vix)
    columns = [name for name in features.columns if features[name].notna().any()]
    trade_params = replace(base, exit_on_sell=False)

    folds: list[dict] = []
    equity: list[dict] = []
    trades: list[dict] = []
    importance = np.zeros(len(columns))
    capital = initial_capital
    start = 0
    tested_until = train_days

    while start + train_days + test_days <= len(frame):
        train_end = start + train_days
        test_end = train_end + test_days
        train_candles = frame.iloc[start:train_end].reset_index(drop=True)
        test_candles = frame.iloc[train_end:test_end].reset_index(drop=True)

        labels = triple_barrier_labels(
            train_candles, base.target_pct, base.stop_pct, base.time_limit_days
        )
        train_features = features.iloc[start:train_end].reset_index(drop=True)[columns]
        usable = labels.notna() & (np.arange(len(train_candles)) >= WARMUP)
        x_train = train_features[usable]
        y_train = labels[usable].astype(int)

        test_features = features.iloc[train_end:test_end].reset_index(drop=True)[columns]
        if len(y_train) >= MIN_TRAIN_ROWS and y_train.nunique() == 2:
            model = _new_model()
            model.fit(x_train, y_train)
            probability = model.predict_proba(test_features)[:, 1]
            importance += model.feature_importances_
        else:
            probability = np.zeros(len(test_candles))

        allowed = probability >= threshold
        if trend_filter:
            allowed = allowed & (test_features["dist_sma200"].fillna(-1).to_numpy() > 0)
        signals = pd.DataFrame(
            {"buy": allowed, "sell": np.zeros(len(test_candles), dtype=bool)}
        )
        result = run_backtest(
            test_candles, trade_params, costs=costs, initial_capital=capital, signals=signals
        )

        equity.extend(result["equity"])
        trades.extend(result["trades"])
        buy_hold = (test_candles["close"].iloc[-1] / test_candles["close"].iloc[0] - 1) * 100
        folds.append(
            {
                "test_start": _day(test_candles["date"].iloc[0]),
                "test_end": _day(test_candles["date"].iloc[-1]),
                "train_rows": int(len(y_train)),
                "train_win_rate_pct": round(float(y_train.mean() * 100), 2) if len(y_train) else 0.0,
                "signals": int(signals["buy"].sum()),
                "test_return_pct": round((result["metrics"]["final_equity"] / capital - 1) * 100, 2),
                "test_buy_hold_pct": round(float(buy_hold), 2),
                "test_trades": result["metrics"]["trades"],
            }
        )
        capital = result["metrics"]["final_equity"]
        tested_until = test_end
        start += test_days

    out_of_sample = frame.iloc[train_days:tested_until].reset_index(drop=True)
    metrics = compute_metrics(
        pd.Series([point["equity"] for point in equity]), trades, out_of_sample, initial_capital
    )
    total = importance.sum()
    ranked = sorted(
        (
            {"feature": name, "importance": round(float(value / total), 4) if total else 0.0}
            for name, value in zip(columns, importance)
        ),
        key=lambda item: item["importance"],
        reverse=True,
    )
    return {
        "metrics": metrics,
        "folds": folds,
        "equity": equity,
        "fold_count": len(folds),
        "positive_folds": sum(1 for fold in folds if fold["test_return_pct"] > 0),
        "trade_count": len(trades),
        "threshold": threshold,
        "trend_filter": trend_filter,
        "used_vix": vix is not None,
        "importances": ranked,
        "train_days": train_days,
        "test_days": test_days,
    }

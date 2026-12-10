import threading

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, run_backtest
from app.backtest.walkforward import walk_forward
from app.features.candles import PATTERN_COLUMNS, build_features
from app.models.lgbm_walkforward import model_walk_forward
from app.config import DEFAULT_START, DEFAULT_SYMBOL
from app.data import angel, downloader, store
from app.data.live import LiveFeed
from app.data.quality import check_candles
from app.data.universe import NIFTY50
from app.portfolio.momentum import backtest_momentum, rank_stocks
from app.tips.generator import build_tip
from app.tips.model_tip import model_tip

VIX_SYMBOL = "^INDIAVIX"
UNIVERSE_STATUS: dict = {"running": False, "done": 0, "total": 0, "failed": [], "message": ""}
UNIVERSE_LOCK = threading.Lock()

app = FastAPI(title="Nifty Signal Lab")
feed = LiveFeed()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class DownloadRequest(BaseModel):
    symbol: str = DEFAULT_SYMBOL
    start: str = DEFAULT_START


class StrategyRequest(BaseModel):
    symbol: str = DEFAULT_SYMBOL
    fast: int = Field(20, ge=2, le=200)
    slow: int = Field(50, ge=3, le=400)
    target_pct: float = Field(4.0, gt=0, le=50)
    stop_pct: float = Field(2.0, gt=0, le=50)
    time_limit_days: int = Field(10, ge=1, le=250)
    exit_on_sell: bool = True
    initial_capital: float = Field(100000.0, gt=0)

    def params(self) -> StrategyParams:
        return StrategyParams(
            fast=self.fast,
            slow=self.slow,
            target_pct=self.target_pct,
            stop_pct=self.stop_pct,
            time_limit_days=self.time_limit_days,
            exit_on_sell=self.exit_on_sell,
        )


class WalkForwardRequest(StrategyRequest):
    train_days: int = Field(756, ge=60, le=5000)
    test_days: int = Field(252, ge=20, le=2000)
    fast_grid: list[int] = Field(default_factory=lambda: [5, 10, 20], max_length=10)
    slow_grid: list[int] = Field(default_factory=lambda: [30, 50, 100, 200], max_length=10)


class ModelRequest(StrategyRequest):
    train_days: int = Field(756, ge=300, le=5000)
    test_days: int = Field(252, ge=20, le=2000)
    threshold: float | None = Field(None, gt=0, lt=1)
    use_vix: bool = False
    trend_filter: bool = False


def _candles_or_404(conn, symbol: str):
    candles = store.load_candles(conn, symbol)
    if candles.empty:
        raise HTTPException(status_code=404, detail=f"No data stored for {symbol}. Download it first.")
    return candles


@app.on_event("startup")
def start_live_feed() -> None:
    try:
        angel.credentials()
    except angel.AngelError as error:
        feed.message = str(error)
        return
    feed.start()


@app.get("/api/price")
def price() -> dict:
    return feed.snapshot()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/symbols")
def symbols() -> list[dict]:
    with store.connect() as conn:
        return store.list_symbols(conn)


@app.post("/api/download")
def download(request: DownloadRequest) -> dict:
    try:
        candles = downloader.fetch_yahoo(request.symbol, request.start)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    with store.connect() as conn:
        count = store.upsert_candles(conn, request.symbol, candles)
    return {
        "symbol": request.symbol,
        "candles": count,
        "first_date": candles["date"].iloc[0].strftime("%Y-%m-%d"),
        "last_date": candles["date"].iloc[-1].strftime("%Y-%m-%d"),
    }


@app.post("/api/download/angel")
def download_angel(request: DownloadRequest) -> dict:
    try:
        candles = angel.fetch_daily(request.symbol, request.start)
    except angel.AngelError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Angel One request failed: {error}") from error
    with store.connect() as conn:
        count = store.upsert_candles(conn, request.symbol, candles)
    return {
        "symbol": request.symbol,
        "candles": count,
        "first_date": candles["date"].iloc[0].strftime("%Y-%m-%d"),
        "last_date": candles["date"].iloc[-1].strftime("%Y-%m-%d"),
    }


def _download_universe(start: str) -> None:
    try:
        instruments = angel.resolve_instruments(NIFTY50)
        client = angel.login()
        UNIVERSE_STATUS.update(total=len(NIFTY50), done=0, failed=[], message="Downloading")
        for name in NIFTY50:
            try:
                if name not in instruments:
                    raise angel.AngelError("symbol not found in Angel One list")
                candles = angel.fetch_daily(name, start, client=client, instrument=instruments[name])
                with store.connect() as conn:
                    store.upsert_candles(conn, name, candles)
            except Exception as error:
                UNIVERSE_STATUS["failed"].append(f"{name}: {error}")
            UNIVERSE_STATUS["done"] += 1
        UNIVERSE_STATUS["message"] = "Finished"
    except Exception as error:
        UNIVERSE_STATUS["message"] = f"Stopped: {error}"
    finally:
        UNIVERSE_STATUS["running"] = False


@app.post("/api/download/universe")
def download_universe(request: DownloadRequest) -> dict:
    with UNIVERSE_LOCK:
        if UNIVERSE_STATUS["running"]:
            return dict(UNIVERSE_STATUS)
        UNIVERSE_STATUS.update(running=True, done=0, total=len(NIFTY50), failed=[], message="Starting")
    threading.Thread(target=_download_universe, args=(request.start,), daemon=True).start()
    return dict(UNIVERSE_STATUS)


@app.get("/api/download/universe/status")
def download_universe_status() -> dict:
    return dict(UNIVERSE_STATUS)


@app.get("/api/longterm")
def longterm(top_n: int = 10, rebalance_days: int = 21) -> dict:
    top_n = min(max(top_n, 3), 30)
    rebalance_days = min(max(rebalance_days, 5), 126)
    series = {}
    with store.connect() as conn:
        for name in NIFTY50:
            candles = store.load_candles(conn, name)
            if not candles.empty:
                series[name] = candles.set_index("date")["close"]
    if len(series) < 10:
        raise HTTPException(status_code=404, detail="Download the Nifty 50 stocks first (need at least 10).")
    closes = pd.DataFrame(series).sort_index()
    try:
        result = backtest_momentum(closes, top_n=top_n, rebalance_days=rebalance_days, costs=CostModel())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    table = rank_stocks(closes.ffill(limit=5))
    result["ranking"] = [
        {
            "symbol": row.symbol,
            "momentum_pct": round(float(row.momentum_pct), 2),
            "volatility_pct": round(float(row.volatility_pct), 2),
            "above_200d": bool(row.above_200d),
        }
        for row in table.head(20).itertuples(index=False)
    ]
    result["as_of"] = closes.index[-1].strftime("%Y-%m-%d")
    result["top_n"] = top_n
    return result


@app.post("/api/backtest")
def backtest(request: StrategyRequest) -> dict:
    if request.fast >= request.slow:
        raise HTTPException(status_code=422, detail="fast must be smaller than slow")
    with store.connect() as conn:
        candles = _candles_or_404(conn, request.symbol)
    if len(candles) < request.slow + 2:
        raise HTTPException(status_code=422, detail="Not enough history for these settings")
    result = run_backtest(
        candles,
        request.params(),
        costs=CostModel(),
        initial_capital=request.initial_capital,
    )
    result["symbol"] = request.symbol
    return result


@app.post("/api/walkforward")
def walkforward(request: WalkForwardRequest) -> dict:
    with store.connect() as conn:
        candles = _candles_or_404(conn, request.symbol)
    try:
        result = walk_forward(
            candles,
            request.params(),
            train_days=request.train_days,
            test_days=request.test_days,
            fast_grid=request.fast_grid,
            slow_grid=request.slow_grid,
            costs=CostModel(),
            initial_capital=request.initial_capital,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    result["symbol"] = request.symbol
    return result


@app.post("/api/model/walkforward")
def model_walkforward(request: ModelRequest) -> dict:
    with store.connect() as conn:
        candles = _candles_or_404(conn, request.symbol)
        vix = store.load_candles(conn, VIX_SYMBOL) if request.use_vix else None
    if vix is not None and vix.empty:
        raise HTTPException(status_code=404, detail=f"No data stored for {VIX_SYMBOL}. Download it first.")
    try:
        result = model_walk_forward(
            candles,
            request.params(),
            train_days=request.train_days,
            test_days=request.test_days,
            threshold=request.threshold,
            costs=CostModel(),
            initial_capital=request.initial_capital,
            vix=vix,
            trend_filter=request.trend_filter,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    result["symbol"] = request.symbol
    return result


@app.post("/api/update/angel")
def update_angel(request: DownloadRequest) -> dict:
    with store.connect() as conn:
        stored = store.load_candles(conn, request.symbol)
    if stored.empty:
        raise HTTPException(status_code=404, detail="Download full history first.")
    since = (stored["date"].iloc[-1] - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    try:
        candles = angel.fetch_daily(request.symbol, since)
    except angel.AngelError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"Angel One request failed: {error}") from error
    with store.connect() as conn:
        store.upsert_candles(conn, request.symbol, candles)
    return {"symbol": request.symbol, "last_date": candles["date"].iloc[-1].strftime("%Y-%m-%d")}


@app.post("/api/model/tip")
def model_tip_endpoint(request: ModelRequest) -> dict:
    with store.connect() as conn:
        candles = _candles_or_404(conn, request.symbol)
    try:
        tip = model_tip(request.symbol, candles, request.params(), threshold=request.threshold, costs=CostModel())
        standing = model_walk_forward(
            candles,
            request.params(),
            train_days=1008,
            test_days=252,
            threshold=request.threshold,
            costs=CostModel(),
            initial_capital=request.initial_capital,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    tip["standing"] = {
        "total_return_pct": standing["metrics"]["total_return_pct"],
        "buy_hold_return_pct": standing["metrics"]["buy_hold_return_pct"],
        "max_drawdown_pct": standing["metrics"]["max_drawdown_pct"],
        "positive_folds": standing["positive_folds"],
        "fold_count": standing["fold_count"],
        "trade_count": standing["trade_count"],
    }
    return tip


@app.get("/api/candles")
def candles_with_patterns(symbol: str = DEFAULT_SYMBOL, limit: int = 120) -> list[dict]:
    with store.connect() as conn:
        candles = _candles_or_404(conn, symbol)
    flags = build_features(candles)[PATTERN_COLUMNS]
    frame = candles.join(flags).tail(min(max(limit, 10), 1000))
    return [
        {
            "date": row.date.strftime("%Y-%m-%d"),
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "patterns": [name for name in PATTERN_COLUMNS if getattr(row, name) == 1],
        }
        for row in frame.itertuples(index=False)
    ]


@app.get("/api/quality")
def quality(symbol: str = DEFAULT_SYMBOL) -> dict:
    with store.connect() as conn:
        candles = _candles_or_404(conn, symbol)
    return {"symbol": symbol, **check_candles(candles)}


@app.get("/api/tips")
def tips(limit: int = 100) -> list[dict]:
    with store.connect() as conn:
        return store.list_tips(conn, limit=min(max(limit, 1), 500))


@app.post("/api/tips/generate")
def generate_tip(request: StrategyRequest) -> dict:
    if request.fast >= request.slow:
        raise HTTPException(status_code=422, detail="fast must be smaller than slow")
    with store.connect() as conn:
        candles = _candles_or_404(conn, request.symbol)
        tip = build_tip(request.symbol, candles, request.params())
        if tip is None:
            return {"tip": None, "message": "No fresh signal on the latest candle."}
        tip_id = store.insert_tip(conn, tip)
    return {"tip": tip, "created": tip_id is not None}

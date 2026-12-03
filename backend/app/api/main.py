from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, run_backtest
from app.backtest.walkforward import walk_forward
from app.config import DEFAULT_START, DEFAULT_SYMBOL
from app.data import downloader, store
from app.tips.generator import build_tip

app = FastAPI(title="Nifty Signal Lab")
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


def _candles_or_404(conn, symbol: str):
    candles = store.load_candles(conn, symbol)
    if candles.empty:
        raise HTTPException(status_code=404, detail=f"No data stored for {symbol}. Download it first.")
    return candles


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

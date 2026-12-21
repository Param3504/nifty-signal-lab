# Nifty Signal Lab

A small research lab for Indian index and stock signals. It downloads daily candles, backtests a moving-average crossover baseline with realistic NSE costs, and logs buy and sell tips. It never places orders.

The baseline is deliberately simple. Every smarter model added later has to beat it after costs on data it has not seen.

## What is inside

- `backend/` FastAPI service, SQLite storage, data downloader, strategy, backtest engine, tip generator, CLI and tests
- `frontend/` React, Vite and TypeScript dashboard for downloading data, running backtests and reading tips

Backtest rules:

- A signal on a day's close is traded at the next day's open, so there is no look-ahead
- Each trade has a target, a stop and a time limit; if a stop and target both fall inside one candle, the stop wins
- Walk-forward testing chooses settings on a training window and scores them only on the following unseen window
- Costs cover STT, stamp duty, exchange and SEBI charges, GST and slippage

## Run it on Windows (PowerShell)

Backend:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pytest
python -m app.cli download --symbol ^NSEI --start 2015-01-01
python -m app.cli backtest
uvicorn app.api.main:app --reload --port 8000
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

If Yahoo Finance is blocked or empty, download the index history CSV from NSE and load it instead:

```powershell
python -m app.cli download --symbol ^NSEI --csv path\to\file.csv
```

## Angel One data

Copy `backend/.env.example` to `backend/.env` and fill in `ANGEL_API_KEY`, `ANGEL_CLIENT_CODE`, `ANGEL_PIN` and `ANGEL_TOTP_SECRET`. The file is ignored by git and stays on your machine.

```powershell
python -m app.cli angel-check
python -m app.cli angel-download --symbol ^NSEI --start 2015-01-01
```

The dashboard has a matching "Download from Angel One" button. Only market data is read; no orders are placed.

## CLI

```text
python -m app.cli download --symbol ^NSEI --start 2015-01-01
python -m app.cli backtest --fast 20 --slow 50 --target 4 --stop 2 --days 10
python -m app.cli tip --symbol ^NSEI
python -m app.cli walkforward --train-days 756 --test-days 252
python -m app.cli model --train-days 756 --test-days 252
```

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | liveness check |
| GET | `/api/symbols` | stored symbols and date ranges |
| POST | `/api/download` | fetch and store history |
| POST | `/api/backtest` | run the strategy and return metrics, trades and equity |
| POST | `/api/walkforward` | train on past windows, score only on the next unseen windows |
| POST | `/api/tips/generate` | create a tip if the latest candle has a signal |
| GET | `/api/tips` | list logged tips |

Tips are unique per symbol, side and signal date, so checking twice never duplicates one.

Both the crossover tip and the model tip ignore the current day's candle until 15:45 IST, because it is still forming and a signal on it can disappear by the close.

## Roadmap

1. Triple-barrier labels and a LightGBM model against the baseline
2. News features extracted with Claude
3. Paper-trading tracker that scores every logged tip

## Disclaimer

Educational software. Nothing here is investment advice. Past backtest results do not predict future returns. In India, publishing buy and sell recommendations to other people can require SEBI registration, so keep tips private unless you have checked.

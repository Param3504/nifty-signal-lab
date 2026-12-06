import argparse
import json
from pathlib import Path

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, run_backtest
from app.backtest.walkforward import walk_forward
from app.models.lgbm_walkforward import model_walk_forward
from app.config import DB_PATH, DEFAULT_START, DEFAULT_SYMBOL
from app.data import angel, downloader, store
from app.tips.generator import build_tip


def _params(args: argparse.Namespace) -> StrategyParams:
    return StrategyParams(
        fast=args.fast,
        slow=args.slow,
        target_pct=args.target,
        stop_pct=args.stop,
        time_limit_days=args.days,
    )


def _add_strategy_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--symbol", default=DEFAULT_SYMBOL)
    parser.add_argument("--fast", type=int, default=20)
    parser.add_argument("--slow", type=int, default=50)
    parser.add_argument("--target", type=float, default=4.0)
    parser.add_argument("--stop", type=float, default=2.0)
    parser.add_argument("--days", type=int, default=10)


def main() -> None:
    parser = argparse.ArgumentParser(prog="nsl")
    commands = parser.add_subparsers(dest="command", required=True)

    download = commands.add_parser("download")
    download.add_argument("--symbol", default=DEFAULT_SYMBOL)
    download.add_argument("--start", default=DEFAULT_START)
    download.add_argument("--csv")

    angel_download = commands.add_parser("angel-download")
    angel_download.add_argument("--symbol", default=DEFAULT_SYMBOL)
    angel_download.add_argument("--start", default=DEFAULT_START)

    export = commands.add_parser("export")
    export.add_argument("--symbol", default=DEFAULT_SYMBOL)
    export.add_argument("--out")

    commands.add_parser("angel-check")

    backtest = commands.add_parser("backtest")
    _add_strategy_args(backtest)

    tip = commands.add_parser("tip")
    _add_strategy_args(tip)

    model = commands.add_parser("model")
    _add_strategy_args(model)
    model.add_argument("--train-days", type=int, default=756)
    model.add_argument("--test-days", type=int, default=252)
    model.add_argument("--threshold", type=float)

    walkforward = commands.add_parser("walkforward")
    _add_strategy_args(walkforward)
    walkforward.add_argument("--train-days", type=int, default=756)
    walkforward.add_argument("--test-days", type=int, default=252)

    args = parser.parse_args()

    if args.command == "angel-check":
        try:
            angel.login()
        except angel.AngelError as error:
            raise SystemExit(str(error))
        print("Angel One login works")
        return

    with store.connect() as conn:
        if args.command == "export":
            stored = store.load_candles(conn, args.symbol)
            if stored.empty:
                raise SystemExit(f"No data for {args.symbol}. Run the download command first.")
            name = args.symbol.replace("^", "").replace("/", "_")
            target = Path(args.out) if args.out else DB_PATH.parent / f"{name}.csv"
            stored.to_csv(target, index=False)
            print(f"Wrote {len(stored)} rows to {target.resolve()}")
            return

        if args.command == "angel-download":
            try:
                candles = angel.fetch_daily(args.symbol, args.start)
            except angel.AngelError as error:
                raise SystemExit(str(error))
            count = store.upsert_candles(conn, args.symbol, candles)
            print(f"Stored {count} Angel One candles for {args.symbol}, {candles['date'].iloc[0]:%Y-%m-%d} to {candles['date'].iloc[-1]:%Y-%m-%d}")
            return

        if args.command == "download":
            candles = downloader.read_csv(args.csv) if args.csv else downloader.fetch_yahoo(args.symbol, args.start)
            count = store.upsert_candles(conn, args.symbol, candles)
            print(f"Stored {count} candles for {args.symbol}")
            return

        candles = store.load_candles(conn, args.symbol)
        if candles.empty:
            raise SystemExit(f"No data for {args.symbol}. Run the download command first.")

        if args.command == "backtest":
            result = run_backtest(candles, _params(args), costs=CostModel())
            print(json.dumps(result["metrics"], indent=2))
            return

        if args.command == "model":
            try:
                result = model_walk_forward(
                    candles,
                    _params(args),
                    train_days=args.train_days,
                    test_days=args.test_days,
                    threshold=args.threshold,
                    costs=CostModel(),
                )
            except ValueError as error:
                raise SystemExit(str(error))
            print(json.dumps(result["metrics"], indent=2))
            print(f"Threshold: {result['threshold']}  Folds: {result['fold_count']}, profitable: {result['positive_folds']}")
            for fold in result["folds"]:
                print(
                    f"{fold['test_start']} to {fold['test_end']}  "
                    f"signals {fold['signals']:>3}  trades {fold['test_trades']:>2}  "
                    f"test {fold['test_return_pct']:>7.2f}%  "
                    f"buy and hold {fold['test_buy_hold_pct']:>7.2f}%"
                )
            print("Top features:")
            for item in result["importances"][:8]:
                print(f"  {item['feature']:<12} {item['importance']:.3f}")
            return

        if args.command == "walkforward":
            try:
                result = walk_forward(
                    candles,
                    _params(args),
                    train_days=args.train_days,
                    test_days=args.test_days,
                    costs=CostModel(),
                )
            except ValueError as error:
                raise SystemExit(str(error))
            print(json.dumps(result["metrics"], indent=2))
            print(f"Folds: {result['fold_count']}, profitable: {result['positive_folds']}")
            for fold in result["folds"]:
                print(
                    f"{fold['test_start']} to {fold['test_end']}  "
                    f"{fold['fast']}/{fold['slow']}  "
                    f"test {fold['test_return_pct']:>7.2f}%  "
                    f"buy and hold {fold['test_buy_hold_pct']:>7.2f}%  "
                    f"trades {fold['test_trades']}"
                )
            return

        generated = build_tip(args.symbol, candles, _params(args))
        if generated is None:
            print("No fresh signal on the latest candle.")
            return
        store.insert_tip(conn, generated)
        print(json.dumps(generated, indent=2))


if __name__ == "__main__":
    main()

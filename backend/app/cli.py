import argparse
import json

from app.backtest.costs import CostModel
from app.backtest.engine import StrategyParams, run_backtest
from app.backtest.walkforward import walk_forward
from app.config import DEFAULT_START, DEFAULT_SYMBOL
from app.data import downloader, store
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

    backtest = commands.add_parser("backtest")
    _add_strategy_args(backtest)

    tip = commands.add_parser("tip")
    _add_strategy_args(tip)

    walkforward = commands.add_parser("walkforward")
    _add_strategy_args(walkforward)
    walkforward.add_argument("--train-days", type=int, default=756)
    walkforward.add_argument("--test-days", type=int, default=252)

    args = parser.parse_args()

    with store.connect() as conn:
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

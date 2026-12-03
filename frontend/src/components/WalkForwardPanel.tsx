import { useState } from "react";
import { api } from "../api";
import type { StrategyForm, WalkForwardResult } from "../types";
import EquityChart from "./EquityChart";
import MetricsGrid from "./MetricsGrid";

interface Props {
  form: StrategyForm;
}

const TRADING_DAYS_PER_YEAR = 252;

export default function WalkForwardPanel({ form }: Props) {
  const [trainYears, setTrainYears] = useState(3);
  const [testYears, setTestYears] = useState(1);
  const [result, setResult] = useState<WalkForwardResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      setResult(
        await api.walkForward(
          form,
          Math.round(trainYears * TRADING_DAYS_PER_YEAR),
          Math.round(testYears * TRADING_DAYS_PER_YEAR),
        ),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <div className="card-head">
        <h2>Walk-forward test</h2>
        <button type="button" onClick={run} disabled={busy}>
          {busy ? "Running..." : "Run walk-forward"}
        </button>
      </div>
      <p className="muted">
        Picks the best fast and slow averages on each training window, then trades them on the next unseen window.
        Only the unseen windows are scored.
      </p>
      <div className="row">
        <label>
          Train window (years)
          <input
            type="number"
            min={1}
            step={0.5}
            value={trainYears}
            onChange={(e) => setTrainYears(Number(e.target.value))}
          />
        </label>
        <label>
          Test window (years)
          <input
            type="number"
            min={0.25}
            step={0.25}
            value={testYears}
            onChange={(e) => setTestYears(Number(e.target.value))}
          />
        </label>
      </div>
      {error && <div className="alert">{error}</div>}
      {result && (
        <>
          <MetricsGrid metrics={result.metrics} />
          <p className="muted">
            {result.positive_folds} of {result.fold_count} test windows ended in profit.
          </p>
          <EquityChart points={result.equity} />
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Test window</th>
                  <th>Chosen</th>
                  <th className="num">Train</th>
                  <th className="num">Test</th>
                  <th className="num">Buy and hold</th>
                  <th className="num">Trades</th>
                </tr>
              </thead>
              <tbody>
                {result.folds.map((fold) => (
                  <tr key={fold.test_start}>
                    <td>
                      {fold.test_start} to {fold.test_end}
                    </td>
                    <td>
                      {fold.fast}/{fold.slow}
                    </td>
                    <td className="num">{fold.train_return_pct.toFixed(2)}%</td>
                    <td className={`num ${fold.test_return_pct >= 0 ? "good" : "bad"}`}>
                      {fold.test_return_pct.toFixed(2)}%
                    </td>
                    <td className="num">{fold.test_buy_hold_pct.toFixed(2)}%</td>
                    <td className="num">{fold.test_trades}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

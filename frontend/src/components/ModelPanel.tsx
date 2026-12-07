import { useState } from "react";
import { api } from "../api";
import type { ModelResult, StrategyForm } from "../types";
import EquityChart from "./EquityChart";
import MetricsGrid from "./MetricsGrid";

interface Props {
  form: StrategyForm;
}

const TRADING_DAYS_PER_YEAR = 252;

export default function ModelPanel({ form }: Props) {
  const [trainYears, setTrainYears] = useState(3);
  const [testYears, setTestYears] = useState(1);
  const [confidence, setConfidence] = useState("");
  const [useVix, setUseVix] = useState(false);
  const [trendFilter, setTrendFilter] = useState(false);
  const [result, setResult] = useState<ModelResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      const percent = Number(confidence);
      setResult(
        await api.modelWalkForward(form, {
          train_days: Math.round(trainYears * TRADING_DAYS_PER_YEAR),
          test_days: Math.round(testYears * TRADING_DAYS_PER_YEAR),
          threshold: confidence.trim() !== "" && percent > 0 && percent < 100 ? percent / 100 : undefined,
          use_vix: useVix,
          trend_filter: trendFilter,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const topImportance = result ? Math.max(...result.importances.map((i) => i.importance), 0.0001) : 1;

  return (
    <section className="card">
      <div className="card-head">
        <h2>Candle model (LightGBM)</h2>
        <button type="button" onClick={run} disabled={busy}>
          {busy ? "Training..." : "Train and test"}
        </button>
      </div>
      <p className="muted">
        Learns from candle features on each training window whether the target or the stop comes first, then trades
        only the next unseen window. A buy fires only when the win probability beats the break-even level after costs.
      </p>
      <div className="row">
        <label>
          Train window (years)
          <input
            type="number"
            min={1.5}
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
        <label>
          Min confidence % (blank = auto)
          <input
            type="number"
            min={1}
            max={99}
            step={1}
            value={confidence}
            onChange={(e) => setConfidence(e.target.value)}
          />
        </label>
      </div>
      <label className="check">
        <input type="checkbox" checked={useVix} onChange={(e) => setUseVix(e.target.checked)} />
        Use India VIX (download symbol ^INDIAVIX with Yahoo first)
      </label>
      <label className="check">
        <input type="checkbox" checked={trendFilter} onChange={(e) => setTrendFilter(e.target.checked)} />
        Only buy when price is above the 200-day average
      </label>
      {error && <div className="alert">{error}</div>}
      {result && (
        <>
          <MetricsGrid metrics={result.metrics} />
          <p className="muted">
            Probability threshold {(result.threshold * 100).toFixed(1)}%. {result.positive_folds} of{" "}
            {result.fold_count} test windows ended in profit, {result.trade_count} trades in total.
          </p>
          <EquityChart points={result.equity} />
          <h3>What the model looks at</h3>
          <ul className="bars">
            {result.importances.slice(0, 10).map((item) => (
              <li key={item.feature}>
                <span>{item.feature}</span>
                <div className="bar">
                  <div style={{ width: `${(item.importance / topImportance) * 100}%` }} />
                </div>
                <span className="muted">{(item.importance * 100).toFixed(1)}%</span>
              </li>
            ))}
          </ul>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Test window</th>
                  <th className="num">Train win rate</th>
                  <th className="num">Signals</th>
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
                    <td className="num">{fold.train_win_rate_pct.toFixed(1)}%</td>
                    <td className="num">{fold.signals}</td>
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

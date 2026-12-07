import { useEffect, useState } from "react";
import { api } from "../api";
import type { LongTermResult, UniverseStatus } from "../types";
import EquityChart from "./EquityChart";

interface Props {
  start: string;
}

const pct = (value: number) => `${value.toFixed(2)}%`;

export default function LongTermPanel({ start }: Props) {
  const [topN, setTopN] = useState(10);
  const [rebalanceDays, setRebalanceDays] = useState(21);
  const [status, setStatus] = useState<UniverseStatus | null>(null);
  const [result, setResult] = useState<LongTermResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!status?.running) return;
    const timer = window.setInterval(() => {
      api.universeStatus().then(setStatus).catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [status?.running]);

  const download = async () => {
    setError("");
    try {
      setStatus(await api.downloadUniverse(start));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    }
  };

  const run = async () => {
    setBusy(true);
    setError("");
    try {
      setResult(await api.longTerm(topN, rebalanceDays));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const metrics = result?.metrics;

  return (
    <section className="card">
      <div className="card-head">
        <h2>Long-term stock ranking (Nifty 50)</h2>
        <button type="button" onClick={run} disabled={busy}>
          {busy ? "Running..." : "Rank and test"}
        </button>
      </div>
      <p className="muted">
        Ranks stocks by 12-month momentum (skipping the last month) per unit of volatility, keeps only those above their
        200-day average, and rebalances monthly with delivery costs. The test compares the top picks with holding all 50
        equally. The stock list is today's Nifty 50, so past results look better than they would have in real time.
      </p>
      <button type="button" onClick={download} disabled={status?.running}>
        {status?.running ? `Downloading ${status.done}/${status.total}...` : "Download Nifty 50 stocks from Angel One"}
      </button>
      {status && !status.running && status.message && (
        <p className="muted">
          {status.message}. {status.done}/{status.total} done.
          {status.failed.length > 0 && ` Failed: ${status.failed.join("; ")}`}
        </p>
      )}
      <div className="row">
        <label>
          Number of stocks to hold
          <input type="number" min={3} max={30} value={topN} onChange={(e) => setTopN(Number(e.target.value))} />
        </label>
        <label>
          Rebalance every (trading days)
          <input
            type="number"
            min={5}
            max={126}
            value={rebalanceDays}
            onChange={(e) => setRebalanceDays(Number(e.target.value))}
          />
        </label>
      </div>
      {error && <div className="alert">{error}</div>}
      {result && metrics && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th />
                  <th className="num">Total return</th>
                  <th className="num">Per year</th>
                  <th className="num">Worst fall</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Top {result.top_n} momentum</td>
                  <td className="num">{pct(metrics.total_return_pct)}</td>
                  <td className="num">{pct(metrics.cagr_pct)}</td>
                  <td className="num">{pct(metrics.max_drawdown_pct)}</td>
                </tr>
                <tr>
                  <td>All {result.symbols} equal weight</td>
                  <td className="num">{pct(metrics.benchmark_return_pct)}</td>
                  <td className="num">{pct(metrics.benchmark_cagr_pct)}</td>
                  <td className="num">{pct(metrics.benchmark_max_drawdown_pct)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <EquityChart points={result.equity} />
          <h3>Ranking as of {result.as_of}</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Stock</th>
                  <th className="num">12m momentum</th>
                  <th className="num">Volatility</th>
                  <th>Above 200-day</th>
                </tr>
              </thead>
              <tbody>
                {result.ranking.map((row) => (
                  <tr key={row.symbol}>
                    <td>{row.symbol}</td>
                    <td className={`num ${row.momentum_pct >= 0 ? "good" : "bad"}`}>{pct(row.momentum_pct)}</td>
                    <td className="num">{pct(row.volatility_pct)}</td>
                    <td>{row.above_200d ? "yes" : "no"}</td>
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

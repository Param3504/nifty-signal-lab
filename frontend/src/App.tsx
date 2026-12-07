import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import DataViewer from "./components/DataViewer";
import EquityChart from "./components/EquityChart";
import MetricsGrid from "./components/MetricsGrid";
import LongTermPanel from "./components/LongTermPanel";
import PriceBar from "./components/PriceBar";
import ModelTipPanel from "./components/ModelTipPanel";
import ModelPanel from "./components/ModelPanel";
import TipsPanel from "./components/TipsPanel";
import TradesTable from "./components/TradesTable";
import WalkForwardPanel from "./components/WalkForwardPanel";
import type { BacktestResult, StrategyForm, SymbolInfo, Tip } from "./types";

const DEFAULT_FORM: StrategyForm = {
  symbol: "^NSEI",
  fast: 20,
  slow: 50,
  target_pct: 4,
  stop_pct: 2,
  time_limit_days: 10,
  exit_on_sell: true,
  initial_capital: 100000,
};

const NUMERIC_FIELDS: { key: keyof StrategyForm; label: string; step?: number }[] = [
  { key: "fast", label: "Fast average (days)" },
  { key: "slow", label: "Slow average (days)" },
  { key: "target_pct", label: "Target %", step: 0.5 },
  { key: "stop_pct", label: "Stop %", step: 0.5 },
  { key: "time_limit_days", label: "Time limit (days)" },
  { key: "initial_capital", label: "Capital", step: 10000 },
];

export default function App() {
  const [form, setForm] = useState<StrategyForm>(DEFAULT_FORM);
  const [symbols, setSymbols] = useState<SymbolInfo[]>([]);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [tips, setTips] = useState<Tip[]>([]);
  const [start, setStart] = useState("2015-01-01");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [tipMessage, setTipMessage] = useState("");
  const [busy, setBusy] = useState<"" | "download" | "backtest" | "tip">("");

  const [dataVersion, setDataVersion] = useState(0);

  const refresh = useCallback(async () => {
    setDataVersion((n) => n + 1);
    const [symbolList, tipList] = await Promise.all([api.symbols(), api.tips()]);
    setSymbols(symbolList);
    setTips(tipList);
  }, []);

  useEffect(() => {
    refresh().catch(() => setError("Backend is not reachable. Start it on port 8000."));
  }, [refresh]);

  const run = async (kind: "download" | "backtest" | "tip", task: () => Promise<void>) => {
    setBusy(kind);
    setError("");
    try {
      await task();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy("");
    }
  };

  const download = () =>
    run("download", async () => {
      const info = await api.download(form.symbol, start);
      setStatus(`Stored ${info.candles} candles for ${info.symbol} (${info.first_date} to ${info.last_date})`);
      await refresh();
    });

  const downloadAngel = () =>
    run("download", async () => {
      const info = await api.downloadAngel(form.symbol, start);
      setStatus(`Stored ${info.candles} Angel One candles for ${info.symbol} (${info.first_date} to ${info.last_date})`);
      await refresh();
    });

  const backtest = () =>
    run("backtest", async () => {
      setResult(await api.backtest(form));
    });

  const generate = () =>
    run("tip", async () => {
      const response = await api.generateTip(form);
      setTipMessage(response.tip ? "" : response.message ?? "");
      await refresh();
    });

  const setNumber = (key: keyof StrategyForm, value: string) =>
    setForm((current) => ({ ...current, [key]: Number(value) }));

  return (
    <main className="page">
      <header className="hero">
        <h1>Nifty Signal Lab</h1>
        <p>Backtest a moving-average baseline with real Indian trading costs, then log buy and sell tips.</p>
      </header>

      <PriceBar />

      {error && <div className="alert">{error}</div>}

      <ModelTipPanel form={form} onUpdated={refresh} />

      <div className="grid">
        <section className="card">
          <h2>Data</h2>
          <div className="row">
            <label>
              Symbol
              <input
                value={form.symbol}
                onChange={(e) => setForm({ ...form, symbol: e.target.value.trim() })}
                list="stored-symbols"
              />
              <datalist id="stored-symbols">
                {symbols.map((s) => (
                  <option key={s.symbol} value={s.symbol} />
                ))}
              </datalist>
            </label>
            <label>
              From
              <input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
            </label>
          </div>
          <button type="button" onClick={download} disabled={busy !== ""}>
            {busy === "download" ? "Downloading..." : "Download history"}
          </button>
          <button type="button" onClick={downloadAngel} disabled={busy !== ""}>
            Download from Angel One
          </button>
          {status && <p className="muted">{status}</p>}
          {symbols.length > 0 && (
            <ul className="symbols">
              {symbols.map((s) => (
                <li key={s.symbol}>
                  <button type="button" className="link" onClick={() => setForm({ ...form, symbol: s.symbol })}>
                    {s.symbol}
                  </button>
                  <span className="muted">
                    {s.candles} candles, {s.first_date} to {s.last_date}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card">
          <h2>Strategy</h2>
          <div className="fields">
            {NUMERIC_FIELDS.map((field) => (
              <label key={field.key}>
                {field.label}
                <input
                  type="number"
                  step={field.step ?? 1}
                  value={form[field.key] as number}
                  onChange={(e) => setNumber(field.key, e.target.value)}
                />
              </label>
            ))}
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={form.exit_on_sell}
              onChange={(e) => setForm({ ...form, exit_on_sell: e.target.checked })}
            />
            Exit when the fast average crosses back below
          </label>
          <button type="button" onClick={backtest} disabled={busy !== ""}>
            {busy === "backtest" ? "Running..." : "Run backtest"}
          </button>
        </section>
      </div>

      {symbols.some((s) => s.symbol === form.symbol) && <DataViewer symbol={form.symbol} refreshKey={dataVersion} />}

      {result && (
        <>
          <section className="card">
            <h2>Results for {result.symbol}</h2>
            <MetricsGrid metrics={result.metrics} />
            <p className="muted">Round-trip cost per trade: {result.round_trip_cost_pct}% including slippage.</p>
          </section>
          <section className="card">
            <h2>Equity curve</h2>
            <EquityChart points={result.equity} />
          </section>
          <section className="card">
            <h2>Trades</h2>
            <TradesTable trades={result.trades} />
          </section>
        </>
      )}

      <WalkForwardPanel form={form} />

      <ModelPanel form={form} />

      <LongTermPanel start={start} />

      <TipsPanel tips={tips} onGenerate={generate} busy={busy === "tip"} message={tipMessage} />
    </main>
  );
}

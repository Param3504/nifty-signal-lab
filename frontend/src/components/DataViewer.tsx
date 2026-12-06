import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import type { CandleRow } from "../types";

interface Props {
  symbol: string;
  refreshKey: number;
}

const WIDTH = 900;
const HEIGHT = 300;
const PAD = { top: 12, right: 12, bottom: 24, left: 64 };
const RANGES = [60, 120, 250, 500];

export default function DataViewer({ symbol, refreshKey }: Props) {
  const [limit, setLimit] = useState(120);
  const [rows, setRows] = useState<CandleRow[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    api
      .candles(symbol, limit)
      .then(setRows)
      .catch((err) => {
        setRows([]);
        setError(err instanceof Error ? err.message : "Could not load candles");
      });
  }, [symbol, limit, refreshKey]);

  const chart = useMemo(() => {
    if (rows.length < 2) return null;
    const min = Math.min(...rows.map((r) => r.low));
    const max = Math.max(...rows.map((r) => r.high));
    const span = max - min || 1;
    const innerW = WIDTH - PAD.left - PAD.right;
    const innerH = HEIGHT - PAD.top - PAD.bottom;
    const step = innerW / rows.length;
    const y = (v: number) => PAD.top + (1 - (v - min) / span) * innerH;
    const candles = rows.map((r, i) => {
      const cx = PAD.left + step * i + step / 2;
      const top = y(Math.max(r.open, r.close));
      const bottom = y(Math.min(r.open, r.close));
      return {
        key: r.date,
        cx,
        wickTop: y(r.high),
        wickBottom: y(r.low),
        bodyTop: top,
        bodyHeight: Math.max(bottom - top, 1),
        width: Math.max(step * 0.7, 1),
        up: r.close >= r.open,
        marked: r.patterns.length > 0,
      };
    });
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => ({
      y: PAD.top + (1 - t) * innerH,
      label: Math.round(min + t * span).toLocaleString("en-IN"),
    }));
    return { candles, ticks };
  }, [rows]);

  const table = useMemo(() => [...rows].reverse().slice(0, 40), [rows]);

  return (
    <section className="card">
      <h2>Stored candles: {symbol}</h2>
      <p className="muted">
        Saved in backend/data/nifty.db (table candles). Each row is one trading day: open, high, low, close, volume.
      </p>
      <div className="row">
        {RANGES.map((n) => (
          <button key={n} type="button" className={n === limit ? "" : "link"} onClick={() => setLimit(n)}>
            Last {n}
          </button>
        ))}
      </div>
      {error && <p className="muted">{error}</p>}
      {chart && (
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="chart" role="img" aria-label="Candlestick chart">
          {chart.ticks.map((tick) => (
            <g key={tick.y}>
              <line x1={PAD.left} x2={WIDTH - PAD.right} y1={tick.y} y2={tick.y} className="grid" />
              <text x={PAD.left - 8} y={tick.y + 4} textAnchor="end" className="axis">
                {tick.label}
              </text>
            </g>
          ))}
          {chart.candles.map((c) => (
            <g key={c.key} className={c.up ? "candle-up" : "candle-down"}>
              <line x1={c.cx} x2={c.cx} y1={c.wickTop} y2={c.wickBottom} />
              <rect x={c.cx - c.width / 2} y={c.bodyTop} width={c.width} height={c.bodyHeight} />
              {c.marked && <circle cx={c.cx} cy={HEIGHT - PAD.bottom + 8} r={2} className="marker" />}
            </g>
          ))}
          <text x={PAD.left} y={HEIGHT - 4} className="axis">
            {rows[0].date}
          </text>
          <text x={WIDTH - PAD.right} y={HEIGHT - 4} textAnchor="end" className="axis">
            {rows[rows.length - 1].date}
          </text>
        </svg>
      )}
      {table.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Open</th>
                <th>High</th>
                <th>Low</th>
                <th>Close</th>
                <th>Patterns</th>
              </tr>
            </thead>
            <tbody>
              {table.map((r) => (
                <tr key={r.date}>
                  <td>{r.date}</td>
                  <td>{r.open.toFixed(2)}</td>
                  <td>{r.high.toFixed(2)}</td>
                  <td>{r.low.toFixed(2)}</td>
                  <td>{r.close.toFixed(2)}</td>
                  <td>{r.patterns.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

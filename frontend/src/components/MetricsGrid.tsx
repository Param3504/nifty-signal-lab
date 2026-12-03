import type { Metrics } from "../types";

interface Props {
  metrics: Metrics;
}

const pct = (v: number) => `${v.toFixed(2)}%`;

export default function MetricsGrid({ metrics }: Props) {
  const items: { label: string; value: string; tone?: "good" | "bad" }[] = [
    { label: "Total return", value: pct(metrics.total_return_pct), tone: metrics.total_return_pct >= 0 ? "good" : "bad" },
    { label: "Buy and hold", value: pct(metrics.buy_hold_return_pct) },
    { label: "CAGR", value: pct(metrics.cagr_pct) },
    { label: "Max drawdown", value: pct(metrics.max_drawdown_pct), tone: "bad" },
    { label: "Trades", value: String(metrics.trades) },
    { label: "Win rate", value: pct(metrics.win_rate_pct) },
    { label: "Avg trade", value: pct(metrics.avg_trade_pct) },
    { label: "Profit factor", value: metrics.profit_factor === null ? "n/a" : metrics.profit_factor.toFixed(2) },
    { label: "Fees paid", value: metrics.total_fees.toLocaleString("en-IN") },
    { label: "Final equity", value: metrics.final_equity.toLocaleString("en-IN") },
  ];

  return (
    <div className="metrics">
      {items.map((item) => (
        <div key={item.label} className="metric">
          <span className="metric-label">{item.label}</span>
          <span className={`metric-value ${item.tone ?? ""}`}>{item.value}</span>
        </div>
      ))}
    </div>
  );
}

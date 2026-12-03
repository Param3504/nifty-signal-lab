import { useMemo } from "react";
import type { EquityPoint } from "../types";

interface Props {
  points: EquityPoint[];
}

const WIDTH = 900;
const HEIGHT = 280;
const PAD = { top: 16, right: 16, bottom: 28, left: 64 };

export default function EquityChart({ points }: Props) {
  const chart = useMemo(() => {
    if (points.length < 2) return null;
    const values = points.map((p) => p.equity);
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const innerW = WIDTH - PAD.left - PAD.right;
    const innerH = HEIGHT - PAD.top - PAD.bottom;
    const x = (i: number) => PAD.left + (i / (points.length - 1)) * innerW;
    const y = (v: number) => PAD.top + (1 - (v - min) / span) * innerH;
    const line = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.equity).toFixed(1)}`).join(" ");
    const area = `${line} L${x(points.length - 1).toFixed(1)},${HEIGHT - PAD.bottom} L${PAD.left},${HEIGHT - PAD.bottom} Z`;
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => ({
      y: PAD.top + (1 - t) * innerH,
      label: Math.round(min + t * span).toLocaleString("en-IN"),
    }));
    return { line, area, ticks, first: points[0].date, last: points[points.length - 1].date };
  }, [points]);

  if (!chart) return <p className="muted">Run a backtest to see the equity curve.</p>;

  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="chart" role="img" aria-label="Equity curve">
      {chart.ticks.map((tick) => (
        <g key={tick.y}>
          <line x1={PAD.left} x2={WIDTH - PAD.right} y1={tick.y} y2={tick.y} className="grid" />
          <text x={PAD.left - 8} y={tick.y + 4} textAnchor="end" className="axis">
            {tick.label}
          </text>
        </g>
      ))}
      <path d={chart.area} className="area" />
      <path d={chart.line} className="line" />
      <text x={PAD.left} y={HEIGHT - 8} className="axis">
        {chart.first}
      </text>
      <text x={WIDTH - PAD.right} y={HEIGHT - 8} textAnchor="end" className="axis">
        {chart.last}
      </text>
    </svg>
  );
}

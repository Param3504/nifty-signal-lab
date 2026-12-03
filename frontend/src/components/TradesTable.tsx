import type { Trade } from "../types";

interface Props {
  trades: Trade[];
}

export default function TradesTable({ trades }: Props) {
  if (trades.length === 0) return <p className="muted">No trades in this run.</p>;

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Entry</th>
            <th>Exit</th>
            <th className="num">Entry price</th>
            <th className="num">Exit price</th>
            <th className="num">P&amp;L</th>
            <th className="num">Return</th>
            <th>Reason</th>
          </tr>
        </thead>
        <tbody>
          {[...trades].reverse().map((trade) => (
            <tr key={`${trade.entry_date}-${trade.exit_date}`}>
              <td>{trade.entry_date}</td>
              <td>{trade.exit_date}</td>
              <td className="num">{trade.entry_price.toLocaleString("en-IN")}</td>
              <td className="num">{trade.exit_price.toLocaleString("en-IN")}</td>
              <td className={`num ${trade.pnl >= 0 ? "good" : "bad"}`}>{trade.pnl.toLocaleString("en-IN")}</td>
              <td className={`num ${trade.return_pct >= 0 ? "good" : "bad"}`}>{trade.return_pct.toFixed(2)}%</td>
              <td>
                <span className={`tag tag-${trade.reason}`}>{trade.reason}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

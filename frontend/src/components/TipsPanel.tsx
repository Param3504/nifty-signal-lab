import type { Tip } from "../types";

interface Props {
  tips: Tip[];
  onGenerate: () => void;
  busy: boolean;
  message: string;
}

const price = (v: number | null) => (v === null ? "-" : v.toLocaleString("en-IN"));

export default function TipsPanel({ tips, onGenerate, busy, message }: Props) {
  return (
    <section className="card">
      <div className="card-head">
        <h2>Tips</h2>
        <button type="button" onClick={onGenerate} disabled={busy}>
          {busy ? "Checking..." : "Check latest signal"}
        </button>
      </div>
      {message && <p className="muted">{message}</p>}
      {tips.length === 0 ? (
        <p className="muted">No tips logged yet.</p>
      ) : (
        <ul className="tips">
          {tips.map((tip) => (
            <li key={tip.id ?? `${tip.symbol}-${tip.signal_date}-${tip.side}`} className={`tip tip-${tip.side}`}>
              <div className="tip-top">
                <strong>{tip.side.toUpperCase()}</strong>
                <span>{tip.symbol}</span>
                <span className="muted">{tip.signal_date}</span>
              </div>
              {tip.side === "buy" && (
                <div className="tip-levels">
                  <span>Entry {price(tip.entry_low)} - {price(tip.entry_high)}</span>
                  <span>Target {price(tip.target)}</span>
                  <span>Stop {price(tip.stop)}</span>
                  <span>Hold up to {tip.time_limit_days} days</span>
                </div>
              )}
              <p className="muted">{tip.rationale}</p>
            </li>
          ))}
        </ul>
      )}
      <p className="disclaimer">
        Educational tips from a rule-based baseline. Not investment advice and not a recommendation to trade.
      </p>
    </section>
  );
}

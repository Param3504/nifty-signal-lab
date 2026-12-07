import { useState } from "react";
import { api } from "../api";
import type { ModelTip, StrategyForm } from "../types";

interface Props {
  form: StrategyForm;
  onUpdated: () => Promise<void>;
}

const price = (value: number | null) => (value === null ? "-" : value.toLocaleString("en-IN"));

export default function ModelTipPanel({ form, onUpdated }: Props) {
  const [tip, setTip] = useState<ModelTip | null>(null);
  const [busy, setBusy] = useState<"" | "update" | "tip">("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const run = async (kind: "update" | "tip", task: () => Promise<void>) => {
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

  const update = () =>
    run("update", async () => {
      const info = await api.updateAngel(form.symbol);
      setNote(`Latest candle: ${info.last_date}`);
      await onUpdated();
    });

  const generate = () =>
    run("tip", async () => {
      setTip(await api.modelTip(form));
    });

  const standing = tip?.standing;

  return (
    <section className="card">
      <div className="card-head">
        <h2>Model tip for the next session ({form.symbol})</h2>
        <div className="row">
          <button type="button" onClick={update} disabled={busy !== ""}>
            {busy === "update" ? "Updating..." : "Update latest data"}
          </button>
          <button type="button" onClick={generate} disabled={busy !== ""}>
            {busy === "tip" ? "Thinking..." : "Get model tip"}
          </button>
        </div>
      </div>
      <p className="muted">
        Trains the candle model on all stored history and reads the latest candle to say buy or no trade for the next session.
      </p>
      {note && <p className="muted">{note}</p>}
      {error && <div className="alert">{error}</div>}
      {tip && standing && (
        <>
          <h3 className={`tip-verdict ${tip.action === "BUY" ? "good" : "bad"}`}>
            {tip.action === "BUY" ? "BUY signal for the next session" : "NO TRADE for the next session"}
          </h3>
          <p>
            Based on the {tip.as_of} close of {price(tip.close)}, the model thinks there is a{" "}
            <strong>{(tip.probability * 100).toFixed(1)}% chance</strong> that the price first rises by the target
            amount before it falls to the stop within {form.time_limit_days} trading days.
            {tip.action === "BUY"
              ? ` That is above the ${(tip.threshold * 100).toFixed(1)}% needed to cover costs, so it signals a buy.`
              : ` It needs at least ${(tip.threshold * 100).toFixed(1)}% to be worth trading after costs, so it stays out.`}
          </p>
          {tip.action === "BUY" ? (
            <div className="table-wrap">
              <table>
                <tbody>
                  <tr>
                    <td>Buy between</td>
                    <td className="num">
                      {price(tip.entry_low)} and {price(tip.entry_high)}
                    </td>
                  </tr>
                  <tr>
                    <td>Sell for profit at (target)</td>
                    <td className="num">{price(tip.target)}</td>
                  </tr>
                  <tr>
                    <td>Sell to limit loss at (stop)</td>
                    <td className="num">{price(tip.stop)}</td>
                  </tr>
                  <tr>
                    <td>If neither is hit, sell after</td>
                    <td className="num">{tip.time_limit_days} trading days</td>
                  </tr>
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">No entry, target or stop is shown because the model does not want to buy today.</p>
          )}
          <p className="muted">How to read this:</p>
          <ul className="tip-steps muted">
            <li>Target and stop are set from the Strategy section: target {form.target_pct}%, stop {form.stop_pct}%.</li>
            <li>On an average day the chance is only {(tip.base_rate * 100).toFixed(1)}%, so most days say no trade.</li>
            <li>This is a signal on the Nifty index. It does not pick a futures or options contract.</li>
          </ul>
          <p className="muted">
            Track record on years the model had not seen, after costs: the model made {standing.total_return_pct.toFixed(1)}%
            while simply holding Nifty made {standing.buy_hold_return_pct.toFixed(1)}%. Only {standing.positive_folds} of{" "}
            {standing.fold_count} yearly test windows were profitable. Treat this tip as an experiment, not advice.
          </p>
        </>
      )}
    </section>
  );
}

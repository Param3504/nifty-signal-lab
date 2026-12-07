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
        Trains the candle model on all stored history and scores the latest candle. This is an index signal only.
        Picking an options or futures contract is not built yet.
      </p>
      {note && <p className="muted">{note}</p>}
      {error && <div className="alert">{error}</div>}
      {tip && standing && (
        <>
          <h3 className={tip.action === "BUY" ? "good" : "muted"}>
            {tip.action} (as of {tip.as_of}, close {price(tip.close)})
          </h3>
          <p>
            Chance of reaching the target before the stop: {(tip.probability * 100).toFixed(1)}%. Needed to trade:{" "}
            {(tip.threshold * 100).toFixed(1)}%. Usual rate on any day: {(tip.base_rate * 100).toFixed(1)}%.
          </p>
          {tip.action === "BUY" && (
            <div className="table-wrap">
              <table>
                <tbody>
                  <tr>
                    <td>Entry</td>
                    <td className="num">
                      {price(tip.entry_low)} to {price(tip.entry_high)}
                    </td>
                  </tr>
                  <tr>
                    <td>Target</td>
                    <td className="num">{price(tip.target)}</td>
                  </tr>
                  <tr>
                    <td>Stop</td>
                    <td className="num">{price(tip.stop)}</td>
                  </tr>
                  <tr>
                    <td>Exit by</td>
                    <td className="num">{tip.time_limit_days} trading days</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}
          <p className="muted">
            Track record on unseen years, after costs: model {standing.total_return_pct.toFixed(1)}% against{" "}
            {standing.buy_hold_return_pct.toFixed(1)}% for buy and hold. {standing.positive_folds} of{" "}
            {standing.fold_count} test windows were profitable. Do not rely on this tip.
          </p>
        </>
      )}
    </section>
  );
}

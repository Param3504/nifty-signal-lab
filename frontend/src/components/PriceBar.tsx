import { useEffect, useState } from "react";
import { api } from "../api";
import type { PriceSnapshot } from "../types";

const REFRESH_MS = 10000;

export default function PriceBar() {
  const [snap, setSnap] = useState<PriceSnapshot | null>(null);

  useEffect(() => {
    const load = () => api.price().then(setSnap).catch(() => undefined);
    load();
    const timer = window.setInterval(load, REFRESH_MS);
    return () => window.clearInterval(timer);
  }, []);

  if (!snap) return null;

  const shown = snap.market_open && snap.price !== null ? snap.price : snap.last_close;
  const reference = snap.market_open && snap.price !== null ? snap.last_close : snap.prev_close;
  const change = shown !== null && reference ? ((shown - reference) / reference) * 100 : null;
  const label = snap.market_open ? `Live, updated ${snap.price_time ?? "-"}` : `Market closed, last close ${snap.last_close_date ?? "-"}`;

  return (
    <section className="card price-bar">
      <div>
        <span className="muted">NIFTY 50</span>
        <strong className="price">{shown === null ? "-" : shown.toLocaleString("en-IN")}</strong>
        {change !== null && (
          <span className={change >= 0 ? "good" : "bad"}>
            {change >= 0 ? "+" : ""}
            {change.toFixed(2)}%
          </span>
        )}
      </div>
      <div className="muted">
        {label}. {snap.message}
      </div>
    </section>
  );
}

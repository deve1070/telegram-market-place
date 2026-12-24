"use client";

import { useState } from "react";

type Texts = { orders: string; price: string; lost: string; result: string; compare: string | null; note: string };

/** Lost money a month = orders × average value × lost share. Runs only in the browser. */
export default function Calculator({ t }: { t: Texts }) {
  const [orders, setOrders] = useState(60);
  const [price, setPrice] = useState(800);
  const [lost, setLost] = useState(20);
  const amount = Math.round((orders * price * lost) / 100);
  const shown = new Intl.NumberFormat("en-US").format(amount).replace(/,/g, " ");
  const field = (id: string, label: string, value: number, set: (n: number) => void, max: number) => (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} type="number" inputMode="numeric" min={0} max={max} value={value}
        onChange={(e) => set(Math.max(0, Math.min(max, Number(e.target.value) || 0)))} />
    </div>
  );
  return (
    <div className="grid three" style={{ alignItems: "start" }}>
      <div className="form">
        {field("c-orders", t.orders, orders, setOrders, 100_000)}
        {field("c-price", t.price, price, setPrice, 10_000_000)}
        {field("c-lost", t.lost, lost, setLost, 100)}
      </div>
      <div className="card" aria-live="polite">
        <p style={{ fontSize: 24, fontWeight: 800 }}>{t.result.replace("{amount}", shown)}</p>
        {t.compare && <p className="muted">{t.compare}</p>}
        <p className="small muted" style={{ margin: 0 }}>{t.note}</p>
      </div>
    </div>
  );
}

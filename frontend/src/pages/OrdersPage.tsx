import { useState } from "react";
import { useLoad } from "../api";
import { Badge, Empty, ErrorNote, PageHead, Tabs } from "../components/ui";
import type { Shop } from "../types";
import { day, money, when, type Tone } from "../words";

const TONE: Record<string, Tone> = { processing: "wait", shipped: "quiet", delivered: "good", cancelled: "bad" };
type Tab = "orders" | "customers" | "refunds" | "emails";

export function OrdersPage() {
  const { data, error } = useLoad<Shop>("/shop", 5000);
  const [tab, setTab] = useState<Tab>("orders");
  const [query, setQuery] = useState("");
  if (!data) return error ? <ErrorNote>{error.message}</ErrorNote> : null;

  const names = Object.fromEntries(data.customers.map((c) => [c.customer_id, c.name]));
  const has = (...values: string[]) => values.join(" ").toLowerCase().includes(query.trim().toLowerCase());
  const orders = data.orders.filter((o) => has(o.order_id, o.items, o.status, o.customer_id, names[o.customer_id] ?? ""));
  const customers = data.customers.filter((c) => has(c.customer_id, c.name, c.email));
  const refunds = data.refunds.filter((r) => has(r.order_id)).reverse();
  const emails = data.emails.filter((e) => has(e.to, e.subject)).reverse();
  const shown = { orders, customers, refunds, emails }[tab].length;

  return (
    <>
      <PageHead title="Orders">The shop's live records. Maya's completed actions change them.</PageHead>
      <div className="toolbar">
        <Tabs
          value={tab}
          onChange={setTab}
          options={[
            { value: "orders", label: "Orders", count: data.orders.length },
            { value: "customers", label: "Customers", count: data.customers.length },
            { value: "refunds", label: "Refunds by Maya", count: data.refunds.length },
            { value: "emails", label: "Sent emails", count: data.emails.length },
          ]}
        />
        <input type="search" aria-label="Search" placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      {shown === 0 && <Empty>{query ? "No matches." : "Nothing here yet."}</Empty>}
      {shown > 0 && (
        <div className="table-wrap">
          <table>
            {tab === "orders" && (
              <>
                <thead><tr><th>Order</th><th>Customer</th><th>Item</th><th>Status</th><th className="num">Total</th><th className="num">Refunded</th><th>Return by</th></tr></thead>
                <tbody>{orders.map((o) => (
                  <tr key={o.order_id}>
                    <td><b>{o.order_id}</b></td>
                    <td>{names[o.customer_id]} <span className="muted">{o.customer_id}</span></td>
                    <td>{o.items}{o.notes && <div className="muted">{o.notes}</div>}</td>
                    <td><Badge tone={TONE[o.status] ?? "quiet"}>{o.status}</Badge></td>
                    <td className="num">{money(o.total)}</td>
                    <td className="num">{o.refunded_so_far ? money(o.refunded_so_far) : "–"}</td>
                    <td className="nowrap">{o.status === "cancelled" ? "–" : <>{day(o.return_until)}{!o.within_return_window && <div className="muted">closed</div>}</>}</td>
                  </tr>
                ))}</tbody>
              </>
            )}
            {tab === "customers" && (
              <>
                <thead><tr><th>Id</th><th>Name</th><th>Email</th><th>Address</th></tr></thead>
                <tbody>{customers.map((c) => (
                  <tr key={c.customer_id}><td><b>{c.customer_id}</b></td><td>{c.name}</td><td>{c.email}</td><td>{c.address}</td></tr>
                ))}</tbody>
              </>
            )}
            {tab === "refunds" && (
              <>
                <thead><tr><th>Time</th><th>Order</th><th className="num">Amount</th></tr></thead>
                <tbody>{refunds.map((r, i) => (
                  <tr key={i}><td>{when(r.at)}</td><td><b>{r.order_id}</b></td><td className="num">{money(r.amount)}</td></tr>
                ))}</tbody>
              </>
            )}
            {tab === "emails" && (
              <>
                <thead><tr><th>Time</th><th>To</th><th>Message</th></tr></thead>
                <tbody>{emails.map((e, i) => (
                  <tr key={i}><td className="nowrap">{when(e.at)}</td><td>{e.to}</td><td><b>{e.subject}</b><div className="muted pre">{e.body}</div></td></tr>
                ))}</tbody>
              </>
            )}
          </table>
        </div>
      )}
    </>
  );
}

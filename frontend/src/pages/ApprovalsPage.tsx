import { useState, type FormEvent } from "react";
import { post, saveToken, useLoad } from "../api";
import { Badge, Empty, ErrorNote, PageHead, Tabs } from "../components/ui";
import type { Approval, ApprovalStatus } from "../types";
import { describe, when, type Tone } from "../words";

const TABS: { value: ApprovalStatus; label: string; empty: string }[] = [
  { value: "pending", label: "Pending", empty: "Nothing is waiting for a decision." },
  { value: "approved", label: "Approved", empty: "No approved requests yet." },
  { value: "denied", label: "Declined", empty: "No declined requests yet." },
  { value: "expired", label: "Expired", empty: "No expired requests." },
];

export function ApprovalsPage({ onChange }: { onChange: () => void }) {
  const [tab, setTab] = useState<ApprovalStatus>("pending");
  const [name, setName] = useState(() => localStorage.getItem("approver") ?? "Priya");
  const { data, error, reload } = useLoad<Approval[]>("/approvals", 3000);

  if (error?.status === 401) return <TokenForm onSaved={() => void reload()} />;

  const rows = data?.filter((a) => a.status === tab) ?? [];
  return (
    <>
      <PageHead title="Approvals">Risky actions stop here until a person decides. Nothing runs before that.</PageHead>
      <div className="toolbar">
        <Tabs
          value={tab}
          onChange={setTab}
          options={TABS.map((t) => ({ ...t, count: data?.filter((a) => a.status === t.value).length ?? 0 }))}
        />
        <label className="inline">
          Reviewing as
          <input
            value={name}
            onChange={(e) => {
              setName(e.target.value);
              localStorage.setItem("approver", e.target.value);
            }}
          />
        </label>
      </div>
      {error && <ErrorNote>{error.message}</ErrorNote>}
      {data && rows.length === 0 && <Empty>{TABS.find((t) => t.value === tab)?.empty}</Empty>}
      <div className="cards">
        {rows.map((a) => (
          <Card key={a.id} approval={a} approver={name.trim()} onDone={() => { void reload(); onChange(); }} />
        ))}
      </div>
    </>
  );
}

function result(a: Approval): { label: string; tone: Tone } {
  if (a.status === "pending") return { label: "Pending", tone: "wait" };
  if (a.status === "denied") return { label: "Declined, did not run", tone: "bad" };
  if (a.status === "expired") return { label: "Expired, did not run", tone: "quiet" };
  if (a.result === "completed") return { label: "Approved and completed", tone: "good" };
  if (a.result === "failed") return { label: "Approved, but the action failed", tone: "bad" };
  return { label: "Approved", tone: "good" };
}

function Card({ approval: a, approver, onDone }: { approval: Approval; approver: string; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { label, tone } = result(a);

  async function answer(action: "approve" | "deny") {
    setBusy(true);
    setError("");
    try {
      await post(`/approvals/${a.id}/${action}`, { approver, note });
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card">
      <div className="card-head">
        <h2>{describe(a.tool, a.arguments)}</h2>
        <Badge tone={tone}>{label}</Badge>
      </div>
      <p className="muted">
        Requested {when(a.created_at)}
        {a.status === "pending" && ` · expires ${when(a.expires_at)}`}
        {a.resolved_at && ` · ${a.status === "expired" ? "closed" : `decided by ${a.resolved_by}`} ${when(a.resolved_at)}`}
      </p>
      {a.note && <p className="quote">{a.note}</p>}
      <details>
        <summary>Conversation and guard's reason</summary>
        <pre>{a.excerpt || "No conversation was recorded."}</pre>
        <p className="muted">{a.reason}</p>
      </details>
      {a.status === "pending" && (
        <div className="decide">
          <input aria-label="Note" placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
          <button className="button danger" disabled={busy || !approver} onClick={() => void answer("deny")}>Decline</button>
          <button className="button primary" disabled={busy || !approver} onClick={() => void answer("approve")}>
            {busy ? "Working…" : "Approve"}
          </button>
        </div>
      )}
      {error && <ErrorNote>{error}</ErrorNote>}
    </article>
  );
}

function TokenForm({ onSaved }: { onSaved: () => void }) {
  const [token, setToken] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    saveToken(token.trim());
    onSaved();
  }
  return (
    <>
      <PageHead title="Approvals">Enter the approval token (APPROVAL_TOKEN in .env) to see and answer requests.</PageHead>
      <form className="decide narrow" onSubmit={submit}>
        <input type="password" aria-label="Approval token" value={token} onChange={(e) => setToken(e.target.value)} />
        <button className="button primary" disabled={!token.trim()}>Continue</button>
      </form>
    </>
  );
}

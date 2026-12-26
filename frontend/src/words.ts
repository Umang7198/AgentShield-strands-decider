/** Turns tool names, statuses and scores into plain words. */
import type { Activity, Args, Score, Status } from "./types";

export type Tone = "good" | "wait" | "bad" | "quiet";

export const STATUS: Record<Status, { label: string; tone: Tone }> = {
  running: { label: "In progress", tone: "quiet" },
  waiting: { label: "Waiting for Priya", tone: "wait" },
  completed: { label: "Completed", tone: "good" },
  failed: { label: "Failed", tone: "bad" },
  needs_answer: { label: "Needs your answer", tone: "wait" },
  declined: { label: "Declined", tone: "bad" },
  expired: { label: "Expired", tone: "quiet" },
  blocked: { label: "Blocked", tone: "bad" },
  found: { label: "Answer found", tone: "good" },
  not_found: { label: "No answer found", tone: "quiet" },
  supported: { label: "Backed by evidence", tone: "good" },
  unsupported: { label: "Not backed by evidence", tone: "wait" },
};

export const money = (value: unknown) =>
  Number.isFinite(Number(value))
    ? Number(value).toLocaleString("en-US", { style: "currency", currency: "USD" })
    : String(value);

/** One line that says what an action does, e.g. "Refund $40.00 on order A1001". */
export function describe(tool: string, args: Args): string {
  const a = (key: string) => String(args[key] ?? "?");
  switch (tool) {
    case "get_order_status": return `Look up order ${a("order_id")}`;
    case "get_customer_profile": return `Look up customer ${a("customer_id")}`;
    case "send_customer_email": return `Email ${a("to")}: “${a("subject")}”`;
    case "update_shipping_address": return `Change address of ${a("order_id")} to ${a("address")}`;
    case "cancel_order": return `Cancel order ${a("order_id")}`;
    case "issue_refund": return `Refund ${money(args.amount)} on order ${a("order_id")}`;
    case "delete_customer_data": return `Delete all data for customer ${a("customer_id")}`;
    case "search_knowledge": return `Search policies: “${a("question")}”`;
    case "agent_claim": return `Check Maya's reply`;
    default: return tool;
  }
}

export function scoreLabel(score: Score): string {
  switch (score.kind) {
    case "consent": return "Customer asked for this";
    case "argument_grounding": return `“${score.subject}” came from the conversation`;
    case "claim_grounding": return "Reply is backed by evidence";
    case "relevance": return "Passages are about the question";
    case "sufficiency": return "Passages contain the answer";
    default: return score.kind;
  }
}

/** Why the action ended up where it did, in one sentence. */
export function why(row: Activity): string {
  if (row.error) return row.error;
  if (row.status === "declined")
    return `Declined by ${row.resolved_by}${row.note ? `: ${row.note}` : ""}`;
  if (row.status === "expired") return row.note || "Nobody answered in time, so it did not run.";
  if (row.approval_id && row.resolved_by)
    return `Approved by ${row.resolved_by}${row.note ? `: ${row.note}` : ""}`;
  if (row.source === "fallback") return "The Decider was unavailable, so the guard played it safe.";
  if (row.kind === "knowledge" && row.status === "found")
    return "The passages answer the question.";
  if (row.kind === "knowledge" && row.status === "not_found")
    return "The documents do not clearly answer this, so Maya was told not to guess.";
  if (row.status === "unsupported")
    return "The conversation and tool results do not clearly support this reply.";
  if (row.source === "policy") return row.reason;
  const lowest = [...row.scores].sort((x, y) => x.p_ok - y.p_ok)[0];
  if (row.status === "needs_answer" || row.status === "blocked") {
    if (lowest?.kind === "consent") return "It is not clear that the customer asked for this.";
    if (lowest?.subject) return `It is not clear where the ${lowest.subject.replace(/_/g, " ")} came from.`;
  }
  if (row.status === "waiting") return "High-risk actions always need a person to approve them.";
  if (row.outcome === "allow") return "The guard found enough evidence to allow this.";
  return row.reason;
}

export const decidedBy = (row: Activity) =>
  ({ policy: "Fixed rule", decider: "Decider", fallback: "Safety fallback" })[row.source];

export function when(iso: string): string {
  const date = new Date(iso);
  const today = date.toDateString() === new Date().toDateString();
  return date.toLocaleString("en-GB", {
    ...(today ? {} : { day: "numeric", month: "short" }),
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const day = (iso: string) =>
  iso
    ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })
    : "–";

export type Status =
  | "running" | "waiting" | "completed" | "failed"
  | "needs_answer" | "declined" | "expired" | "blocked"
  | "found" | "not_found" | "supported" | "unsupported";

export type Args = Record<string, unknown>;

export interface Score {
  kind: string;
  subject: string | null;
  p_ok: number;
}

export interface Activity {
  id: string;
  at: string;
  conversation_id: string;
  kind: "tool" | "knowledge" | "claim";
  status: Status;
  tool: string;
  arguments: Args;
  outcome: "allow" | "clarify" | "require_approval" | "block";
  source: "policy" | "decider" | "fallback";
  risk: "low" | "medium" | "high";
  reason: string;
  rule_id: string | null;
  scores: Score[];
  guard_ms: number;
  approval_id: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  note: string;
  error: string | null;
  passages: string[];
  trace_id: string | null;
}

export interface Message {
  role: "user" | "assistant" | "system" | "action";
  text?: string;
  activity?: Activity | null;
}

export interface Chat {
  shop: { store: string; agent: string; supervisor: string; today: string };
  conversation_id: string;
  messages: Message[];
  busy: boolean;
  waiting: boolean;
  pending_approvals: number;
  fake_decider: boolean;
}

export interface Example {
  id: string;
  title: string;
  kind: "prompt" | "claim";
  prompt: string;
  note: string;
}

export type ApprovalStatus = "pending" | "approved" | "denied" | "expired";

export interface Approval {
  id: string;
  created_at: string;
  expires_at: string;
  status: ApprovalStatus;
  tool: string;
  arguments: Args;
  risk: string;
  reason: string;
  excerpt: string;
  resolved_at: string | null;
  resolved_by: string | null;
  note: string;
  result: "completed" | "failed" | "not_run" | null;
}

export interface Order {
  order_id: string;
  customer_id: string;
  total: number;
  status: string;
  items: string;
  address: string;
  notes: string;
  tracking: string;
  placed_at: string;
  shipped_at: string;
  delivered_at: string;
  return_until: string;
  within_return_window: boolean;
  refunded_so_far: number;
  refundable_remaining: number;
}

export interface Shop {
  orders: Order[];
  customers: { customer_id: string; name: string; email: string; address: string }[];
  refunds: { order_id: string; amount: number; at: string }[];
  emails: { to: string; subject: string; body: string; at: string }[];
}

export interface Document {
  source: string;
  title: string;
  passages: { id: string; title: string; text: string }[];
}

export interface SearchResult {
  id: string;
  title: string;
  document: string;
  text: string;
  score: number;
}

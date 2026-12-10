export type Role = "owner" | "operator" | "viewer";
export type Identity = {
  user: { id: string; email: string; display_name: string };
  csrf_token: string;
  workspaces: { id: string; name: string; role: Role }[];
};
export type Order = {
  id: string;
  external_id: string;
  order_number: string;
  customer: string;
  amount_cents: number;
  currency: string;
  status:
    "pending_approval" | "queued" | "delivered" | "rejected" | "dead_letter";
  scenario: "success" | "transient" | "permanent" | "timeout_once";
  created_at: string;
  updated_at: string;
  delivery_id: string | null;
  delivery_state: string | null;
  attempts: number | null;
  last_error: string | null;
};
export type Audit = {
  id?: string;
  action: string;
  actor: string | null;
  entity_id?: string;
  detail: Record<string, unknown>;
  created_at: string;
};
export type Overview = {
  total_orders: number;
  pending_approvals: number;
  delivered: number;
  dead_letters: number;
  observed_order_value: number;
  attempts: { total: number; accepted: number };
  daily: { day: string; received: number; delivered: number }[];
  recent_audit: Audit[];
};
export type Integration = {
  id: string;
  name: string;
  active: boolean;
  approval_threshold: number;
  created_at: string;
};
export type Member = {
  id: string;
  display_name: string;
  email: string;
  role: Role;
  created_at: string;
};
export type OrderDetail = Omit<
  Order,
  "attempts" | "delivery_id" | "delivery_state" | "last_error"
> & {
  approval: {
    decision: string;
    note: string;
    reviewer: string;
    created_at: string;
  } | null;
  delivery: {
    id: string;
    state: string;
    attempts: number;
    generation: number;
    receipt: string | null;
    last_http_status: number | null;
    last_error: string | null;
    next_attempt_at: string;
    lease_until: string | null;
  } | null;
  attempts: {
    generation: number;
    attempt: number;
    http_status: number | null;
    outcome: string;
    duration_ms: number;
    created_at: string;
  }[];
  timeline: Audit[];
};

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { api, post, patch, response, configure, ApiError } from "./api";
import Icon from "./Icon";
import type {
  Identity,
  Order,
  Overview,
  Integration,
  Member,
  Audit,
  Role,
  OrderDetail,
} from "./types";

type View =
  "overview" | "approvals" | "deliveries" | "integrations" | "audit" | "team";
const money = (value: number) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value / 100);
const moment = (value: string) =>
  new Date(value).toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
const short = (value: string) => value.slice(0, 8);
const statuses: Record<string, string> = {
  pending_approval: "Needs approval",
  queued: "Queued",
  sending: "Dispatching",
  retry_wait: "Retry scheduled",
  delivered: "Delivered",
  dead_letter: "Needs recovery",
  rejected: "Rejected",
  approved: "Approved",
  lease_expired: "Lease recovered",
};
const activity = (value: string) =>
  ({
    "workspace.created": "Workspace created",
    "order.received": "Signed order received",
    "order.approved": "Order approved",
    "order.rejected": "Order rejected",
    "delivery.delivered": "Delivery confirmed",
    "delivery.retry_wait": "Delivery retry scheduled",
    "delivery.dead_letter": "Delivery needs recovery",
    "delivery.replayed": "Delivery replayed",
    "delivery.lease_recovered": "Worker lease recovered",
    "demo.receiver_recovered": "Reference receiver repaired",
    "member.created": "Local member created",
    "member.role_changed": "Member role changed",
    "integration.updated": "Intake settings updated",
  })[value] || value;
function Badge({ state }: { state: string }) {
  return (
    <span className={"badge " + state}>
      <span />
      {statuses[state] || state}
    </span>
  );
}
function Auth({ onIdentity }: { onIdentity: (value: Identity) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<string | null>(null);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const values = new FormData(event.currentTarget);
    const body = {
      email: String(values.get("email")).trim(),
      password: String(values.get("password")),
      ...(mode === "register"
        ? {
            name: String(values.get("name")).trim(),
            workspace_name: String(values.get("workspace")).trim(),
          }
        : {}),
    };
    try {
      onIdentity(await post<Identity>("/auth/" + mode, body));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="auth-shell">
      <section className="auth-story">
        <a className="brand" href="/">
          Dispatch
        </a>
        <div className="auth-story-body">
          <p className="eyebrow">FROM INTAKE TO OUTCOME</p>
          <h1>
            Operations,
            <br />
            with a clear trail.
          </h1>
          <p>
            Bring incoming orders, team approvals and
            <br />
            reliable delivery into one workspace.
          </p>
          <ol className="auth-sequence"><li>Signed intake</li><li>Recorded human approval</li><li>Independent receiver receipt</li></ol>
        </div>
        <p className="auth-story-footer">
          <Icon name="lock" size={14} />
          Separate workspaces. Clear permissions. Recorded actions.
        </p>
      </section>
      <main className="auth-main">
        <div className="auth-top">
          <span>Dispatch / Reference workspace</span>
          <a
            href="https://github.com/SemmAlexx/dispatch"
            target="_blank"
            rel="noreferrer"
          >
            Source & setup <Icon name="arrow" size={14} />
          </a>
        </div>
        <section className="auth-form">
          <div className="auth-symbol">
            <Icon name="relay" size={26} />
          </div>
          <p className="eyebrow">YOUR OPERATIONS DESK</p>
          <h2>
            {mode === "login" ? "Welcome back." : "A workspace of your own."}
          </h2>
          <p>
            {mode === "login"
              ? "Sign in to pick up where your team left off."
              : "Create a local account and a separate company workspace."}
          </p>
          {error && (
            <div className="alert error" role="alert">
              <Icon name="alert" size={16} />
              {error}
            </div>
          )}
          <form onSubmit={submit}>
            {mode === "register" && (
              <>
                <label>
                  Your name
                  <input
                    name="name"
                    autoComplete="name"
                    minLength={2}
                    maxLength={70}
                    required
                    placeholder="Morgan Lee"
                  />
                </label>
                <label>
                  Workspace name
                  <input
                    name="workspace"
                    minLength={2}
                    maxLength={70}
                    required
                    placeholder="Northstar Supply"
                  />
                </label>
              </>
            )}
            <label>
              Email address
              <div className="input-icon">
                <Icon name="mail" size={16} />
                <input
                  name="email"
                  type="email"
                  autoComplete="username"
                  maxLength={120}
                  required
                  placeholder="you@company.com"
                />
              </div>
            </label>
            <label>
              Password
              <div className="input-icon">
                <Icon name="lock" size={16} />
                <input
                  name="password"
                  type="password"
                  autoComplete={
                    mode === "login" ? "current-password" : "new-password"
                  }
                  minLength={mode === "register" ? 12 : 1}
                  maxLength={128}
                  required
                  placeholder={
                    mode === "register"
                      ? "At least 12 characters"
                      : "Your account password"
                  }
                />
              </div>
            </label>
            <button className="button primary auth-submit" disabled={busy}>
              {busy
                ? "Connecting…"
                : mode === "login"
                  ? "Sign in to workspace"
                  : "Create workspace"}
              <Icon name="arrow" size={16} />
            </button>
          </form>
          <p className="auth-switch">
            {mode === "login"
              ? "New to this local workspace?"
              : "Already have an account?"}{" "}
            <button
              onClick={() => {
                setMode(mode === "login" ? "register" : "login");
                setError(null);
              }}
            >
              {mode === "login" ? "Create an account" : "Sign in"}
            </button>
          </p>
          <div className="auth-scope">
            <Icon name="info" size={15} />
            <p>
              A local reference application with synthetic examples.
              <br />
              No emails are sent and no payments are executed.
            </p>
          </div>
        </section>
        <footer className="auth-footer">
          Dispatch 1.2 · PostgreSQL-backed reference application
        </footer>
      </main>
    </div>
  );
}

const OrderTable = ({
  values,
  approval = false,
  onOpen,
}: {
  values: Order[];
  approval?: boolean;
  onOpen: (id: string) => void;
}) => (
  <div className="table-scroll">
    <table className="orders-table">
      <thead>
        <tr>
          <th>Order</th><th>Customer</th>
          <th>Value</th>
          <th>Status</th>
          <th>{approval ? "Received" : "Attempts"}</th>
          <th />
        </tr>
      </thead>
      <tbody>
        {values.map((order) => (
          <tr key={order.id}>
            <td>
              <strong>{order.order_number}</strong>
            </td>
            <td>{order.customer}</td><td className="money">
              {money(order.amount_cents)}
              <small>USD</small>
            </td>
            <td>
              <Badge
                state={
                  order.delivery_state && order.status === "queued"
                    ? order.delivery_state
                    : order.status
                }
              />
            </td>
            <td className="table-muted">
              {approval
                ? moment(order.created_at)
                : order.attempts === null
                  ? "Awaiting review"
                  : order.attempts + " / 3"}
            </td>
            <td>
              <button
                className="row-open"
                aria-label={"Open order " + order.order_number}
                onClick={() => onOpen(order.id)}
              >
                {approval ? "Review" : "Inspect"}
                <Icon name="chevron" size={13} />
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

export default function App() {
  const [identity, setIdentity] = useState<Identity | null>(null),
    [checking, setChecking] = useState(true),
    [workspaceId, setWorkspaceId] = useState(""),
    [view, setView] = useState<View>("overview"),
    [overview, setOverview] = useState<Overview | null>(null),
    [orders, setOrders] = useState<Order[]>([]),
    [integrations, setIntegrations] = useState<Integration[]>([]),
    [receiverUrl, setReceiverUrl] = useState(""),
    [members, setMembers] = useState<Member[]>([]),
    [events, setEvents] = useState<Audit[]>([]),
    [search, setSearch] = useState(""),
    [deliveryFilter, setDeliveryFilter] = useState("all"),
    [error, setError] = useState<string | null>(null),
    [notice, setNotice] = useState<string | null>(null),
    [mutating, setMutating] = useState(false),
    [detailId, setDetailId] = useState<string | null>(null),
    [detail, setDetail] = useState<OrderDetail | null>(null),
    [note, setNote] = useState(""),
    [teamModal, setTeamModal] = useState(false),
    [threshold, setThreshold] = useState("1000.00"),
    [intakeActive, setIntakeActive] = useState(true),
    [revealed, setRevealed] = useState<string | null>(null);
  const epoch = useRef(0),
    refreshing = useRef(false),
    scope = useRef(""),
    detailScope = useRef<string | null>(null),
    settingsLoaded = useRef(""),
    modalRef = useRef<HTMLElement>(null);
  const workspace = identity?.workspaces.find((w) => w.id === workspaceId);
  const role = workspace?.role || "viewer";
  const canOperate = role === "owner" || role === "operator";
  const isOwner = role === "owner";
  function applyIdentity(value: Identity) {
    epoch.current++;
    const previous = localStorage.getItem("opsrelay-workspace");
    const chosen =
      value.workspaces.find((w) => w.id === previous)?.id ||
      value.workspaces[0]?.id ||
      "";
    configure(value.csrf_token, chosen);
    scope.current = chosen;
    setIdentity(value);
    setWorkspaceId(chosen);
    localStorage.setItem("opsrelay-workspace", chosen);
    setOverview(null);
    setOrders([]);
    setDetailId(null);
    setDetail(null);
    setError(null);
  }
  function clearIdentity() {
    epoch.current++;
    configure();
    scope.current = "";
    setIdentity(null);
    setWorkspaceId("");
    setOverview(null);
    setOrders([]);
    setDetailId(null);
    setDetail(null);
    setRevealed(null);
    setTeamModal(false);
  }
  useEffect(() => {
    api<Identity>("/session")
      .then(applyIdentity)
      .catch((e) => {
        if (!(e instanceof ApiError) || e.status !== 401)
          setError(
            "Cannot connect to the local service. Check the server setup.",
          );
      })
      .finally(() => setChecking(false));
    const expired = () => {
      clearIdentity();
      setError("Your session expired. Sign in again.");
    };
    window.addEventListener("opsrelay-session-expired", expired);
    return () =>
      window.removeEventListener("opsrelay-session-expired", expired);
  }, []);
  function switchWorkspace(id: string) {
    if (!identity) return;
    epoch.current++;
    scope.current = id;
    configure(identity.csrf_token, id);
    setWorkspaceId(id);
    localStorage.setItem("opsrelay-workspace", id);
    setOverview(null);
    setOrders([]);
    setMembers([]);
    setEvents([]);
    setIntegrations([]);
    setDetailId(null);
    setDetail(null);
    setRevealed(null);
    settingsLoaded.current = "";
    setError(null);
    setNotice(null);
  }
  const refresh = useCallback(async () => {
    if (!identity || !workspaceId || refreshing.current) return;
    refreshing.current = true;
    const generation = epoch.current;
    try {
      const session = await api<Identity>("/session");
      if (generation !== epoch.current) return;
      if (
        session.user.id !== identity.user.id ||
        !session.workspaces.some((w) => w.id === workspaceId)
      ) {
        applyIdentity(session);
        return;
      }
      configure(session.csrf_token, workspaceId);
      setIdentity((current) =>
        current &&
        JSON.stringify(current.workspaces) ===
          JSON.stringify(session.workspaces) &&
        current.csrf_token === session.csrf_token
          ? current
          : session,
      );
      const [o, r, i, t, a] = await Promise.all([
        api<Overview>("/overview"),
        api<{ orders: Order[] }>("/orders"),
        api<{ integrations: Integration[]; receiver_url: string }>(
          "/integrations",
        ),
        api<{ members: Member[] }>("/team"),
        api<{ events: Audit[] }>("/audit"),
      ]);
      if (generation !== epoch.current) return;
      setOverview(o);
      setOrders(r.orders);
      setIntegrations(i.integrations);
      setReceiverUrl(i.receiver_url);
      setMembers(t.members);
      setEvents(a.events);
      if (settingsLoaded.current !== workspaceId && i.integrations[0]) {
        setThreshold((i.integrations[0].approval_threshold / 100).toFixed(2));
        setIntakeActive(i.integrations[0].active);
        settingsLoaded.current = workspaceId;
      }
    } catch (e) {
      if (generation === epoch.current) setError((e as Error).message);
    } finally {
      refreshing.current = false;
    }
  }, [identity?.user.id, workspaceId]);
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 1400);
    return () => clearInterval(timer);
  }, [refresh]);
  const loadDetail = useCallback(async (id: string) => {
    const generation = epoch.current;
    try {
      const value = await api<OrderDetail>("/orders/" + id);
      if (epoch.current === generation && detailScope.current === id)
        setDetail(value);
    } catch (e) {
      if (epoch.current === generation) setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    if (!detailId) return;
    detailScope.current = detailId;
    void loadDetail(detailId);
    const timer = setInterval(() => void loadDetail(detailId), 1200);
    return () => {
      clearInterval(timer);
      detailScope.current = null;
    };
  }, [detailId, loadDetail]);
  useEffect(() => {
    if (!detailId && !teamModal) return;
    const previous = document.activeElement as HTMLElement | null;
    const elements = () =>
      Array.from(
        modalRef.current?.querySelectorAll<HTMLElement>(
          "button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),a[href]",
        ) || [],
      );
    elements()[0]?.focus();
    const handle = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDetailId(null);
        setTeamModal(false);
        detailScope.current = null;
      }
      if (event.key === "Tab") {
        const items = elements(),
          first = items[0],
          last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", handle);
    return () => {
      document.removeEventListener("keydown", handle);
      if (previous?.isConnected) previous.focus();
    };
  }, [detailId, teamModal]);
  function openOrder(id: string) {
    setDetailId(id);
    setDetail(null);
    setNote("");
    setError(null);
  }
  function closeDetail() {
    setDetailId(null);
    detailScope.current = null;
    setDetail(null);
    setNote("");
  }
  async function action(operation: () => Promise<unknown>, message: string) {
    setMutating(true);
    setError(null);
    try {
      await operation();
      setNotice(message);
      await refresh();
      if (detailId) await loadDetail(detailId);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setMutating(false);
    }
  }
  async function seed() {
    await action(
      () => post("/demo/events"),
      "Seven signed synthetic events submitted. Repeating uses the same event identifiers and creates no duplicate orders.",
    );
  }
  async function decide(decision: "approved" | "rejected") {
    if (!detailId || note.trim().length < 3) return;
    await action(
      () =>
        post("/orders/" + detailId + "/decision", {
          decision,
          note: note.trim(),
        }),
      decision === "approved"
        ? "Approval recorded. The order entered the delivery queue."
        : "Rejection recorded. No delivery was created.",
    );
  }
  async function configureIntegration(event: FormEvent) {
    event.preventDefault();
    const parts = threshold.split(".");
    if (!/^\d+(\.\d{1,2})?$/.test(threshold)) {
      setError("Enter a dollar amount with no more than two decimal places.");
      return;
    }
    const cents =
      Number(parts[0]) * 100 + Number((parts[1] || "").padEnd(2, "0"));
    if (!Number.isSafeInteger(cents) || cents > 100000000) {
      setError("The threshold is outside the supported range.");
      return;
    }
    await action(
      () =>
        patch("/integrations/" + integrations[0].id, {
          active: intakeActive,
          approval_threshold: cents,
        }),
      "Intake settings saved. The threshold applies to new events.",
    );
    settingsLoaded.current = "";
  }
  async function addMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setMutating(true);
    setError(null);
    try {
      await post("/team", {
        name: String(form.get("name")).trim(),
        email: String(form.get("email")).trim(),
        password: String(form.get("password")),
        role: String(form.get("role")),
      });
      setTeamModal(false);
      setNotice("Local member account created. No email was sent.");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setMutating(false);
    }
  }
  async function download() {
    setError(null);
    try {
      const result = await response("/export");
      const blob = await result.blob();
      const href = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = href;
      link.download = "dispatch-workspace.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(href), 5000);
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function signOut() {
    try {
      await post("/auth/logout");
      clearIdentity();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const filteredOrders = orders.filter((o) =>
    (o.order_number + " " + o.customer)
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  const approvals = filteredOrders.filter(
    (o) => o.status === "pending_approval",
  );
  const deliveries = filteredOrders.filter(
    (o) =>
      o.delivery_id &&
      (deliveryFilter === "all" || o.delivery_state === deliveryFilter),
  );
  const navigation: [View, string, string][] = [
    ["overview", "grid", "Overview"],
    ["approvals", "shield", "Approval queue"],
    ["deliveries", "relay", "Deliveries"],
    ["integrations", "plug", "Integrations"],
    ["audit", "list", "Audit trail"],
    ["team", "people", "Team & access"],
  ];
  if (checking)
    return (
      <main className="connecting">
        <Icon name="relay" size={32} />
        <p>Connecting to your operations desk…</p>
      </main>
    );
  if (!identity) return <Auth onIdentity={applyIdentity} />;
  const heading = (
    {
      overview: [
        "Your operations, in sync.",
        "A clear view of incoming work, decisions and delivery.",
      ],
      approvals: [
        "A little review. A lot of confidence.",
        "Orders above the auto-dispatch limit wait for your team.",
      ],
      deliveries: [
        "From dispatch to receipt.",
        "See every attempt. Recover failures without losing the trail.",
      ],
      integrations: [
        "Connected, with boundaries.",
        "One signed intake and a real local reference receiver.",
      ],
      audit: [
        "A trail you can follow.",
        "Recorded workspace actions, decisions and delivery outcomes.",
      ],
      team: [
        "The right people. The right access.",
        "Manage local member accounts and workspace roles.",
      ],
    } as Record<View, string[]>
  )[view];
  const Empty = ({ title, body }: { title: string; body: string }) => (
    <div className="empty-state">
      <Icon name="box" size={37} />
      <h3>{title}</h3>
      <p>{body}</p>

    </div>
  );
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to workspace
      </a>
      <div className="dispatch-masthead" inert={Boolean(detailId||teamModal)}><a className="brand" href="/">Dispatch</a><nav aria-label="Operations navigation">{navigation.map(([key,_icon,label])=><button key={key} aria-label={label} className={"nav-item "+(view===key?"selected":"")} onClick={()=>{setView(key);setSearch("");setError(null)}}>{key==="overview"?"Control room":label}</button>)}</nav><div className="dispatch-user"><span>{role} · {identity.user.display_name}</span><button aria-label="Sign out" onClick={signOut}><Icon name="logout" size={17}/></button></div></div>
      <main className="main" id="main" inert={Boolean(detailId||teamModal)}>
        <div className="page-heading">
          <div>
            <h1>{view==="overview"?"Operations control room":navigation.find(x=>x[0]===view)?.[2]}</h1><p>{view==="overview"?"Approval before delivery · Independent local receiver · No payment handling":heading[1]}</p>
          </div>
          <div className="heading-actions"><label className="workspace-picker"><span className="sr-only">Active workspace</span><select aria-label="Active workspace" value={workspaceId} onChange={e=>switchWorkspace(e.target.value)}>{identity.workspaces.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
            <button className="button secondary" onClick={download}>
              <Icon name="download" size={14} />
              Export workspace
            </button>
            {canOperate && (
              <button
                className="button primary"
                disabled={mutating}
                onClick={seed}
              >
                <Icon name="plus" size={14} />
                {mutating ? "Working…" : "Load sample orders"}
              </button>
            )}
          </div>
        </div>
        {error && (
          <div className="alert error" role="alert">
            <Icon name="alert" size={16} />
            <span>{error}</span>
            <button onClick={() => setError(null)} aria-label="Dismiss error">
              <Icon name="close" size={14} />
            </button>
          </div>
        )}
        {notice && (
          <div className="alert notice" role="status">
            <Icon name="check" size={16} />
            <span>{notice}</span>
            <button onClick={() => setNotice(null)} aria-label="Dismiss notice">
              <Icon name="close" size={14} />
            </button>
          </div>
        )}
        {role === "viewer" && (
          <div className="viewer-note">
            <Icon name="lock" size={13} />
            Viewer access — inspect and export. Changes require an operator or
            owner.
          </div>
        )}
        {!overview ? (
          <div className="loading-panel" role="status">
            Loading the current workspace…
          </div>
        ) : (
          <>
            {view === "overview"&&<>
              <section className="dispatch-stages" aria-label="Order workflow">{[["file","Signed intake",overview.total_orders,"total"],["shield","Review gate",overview.pending_approvals,"pending"],["box","Delivery queue",orders.filter(o=>o.status==="queued").length,"queue"],["check","Receiver receipts",overview.delivered,"delivered"]].map(([icon,label,value,key],i)=><div className="stage" key={String(key)}><Icon name={String(icon)} size={25}/><span>{label}</span><strong data-testid={"metric-"+key}>{value}</strong>{i<3&&<Icon name="arrow" size={20}/>}</div>)}</section>
              <div className="control-grid">
                <section className="panel approval-rail"><div className="panel-heading"><h2>Approval queue <span>{overview.pending_approvals}</span></h2><button onClick={()=>setView("approvals")}>View queue</button></div><p className="panel-intro">Orders above the configured threshold wait for a recorded decision before delivery.</p>{approvals.length?<div className="approval-cards">{approvals.slice(0,4).map(o=><button key={o.id} onClick={()=>openOrder(o.id)}><span><strong>{o.order_number}</strong><small>{o.customer}</small></span><span><b>{money(o.amount_cents)}</b><small>USD</small></span><Icon name="chevron" size={16}/></button>)}</div>:<Empty title="Nothing waiting for review." body="Orders above the configured limit appear here."/>}<p className="rail-policy">Manual review above {integrations[0]?money(integrations[0].approval_threshold):"—"}. Only owners and operators may record a decision.</p></section>
                <section className="panel order-ledger"><div className="panel-heading"><h2>Order ledger <span>{overview.total_orders}</span></h2><span className="tiny-label">Current workspace</span></div><p className="panel-intro">All workspace orders. A confirmed receipt is required for delivered status.</p>{orders.length?<OrderTable values={orders} onOpen={openOrder}/>:<Empty title="No orders in this workspace." body="Load signed synthetic examples to inspect approval and delivery recovery."/>}<p className="ledger-foot">Observed order value {money(overview.observed_order_value)} · Synthetic order amounts; this system executes no payments.</p></section>
                <section className="panel delivery-recovery"><div className="panel-heading"><h2>Delivery recovery <span data-testid="metric-dead">{overview.dead_letters}</span></h2><button onClick={()=>setView("deliveries")}>View deliveries</button></div><p className="panel-intro">Inspect the failure, repair the local reference receiver and replay when ready.</p><div className="table-scroll"><table><thead><tr><th>Order</th><th>Issue</th><th>Attempts</th><th>Updated</th></tr></thead><tbody>{orders.filter(o=>["dead_letter","retry_wait","sending","queued"].includes(o.delivery_state??"")).map(o=><tr key={o.id}><td><button className="order-link" onClick={()=>openOrder(o.id)}>{o.order_number}</button></td><td>{statuses[o.delivery_state??""]??o.delivery_state}</td><td>{o.attempts} / 3</td><td>{moment(o.updated_at)}</td></tr>)}</tbody></table></div>{!orders.some(o=>["dead_letter","retry_wait","sending","queued"].includes(o.delivery_state??""))&&<p className="no-recovery">No delivery currently needs recovery or retry.</p>}</section>
                <section className="panel event-stream"><div className="panel-heading"><h2>Event stream</h2><button onClick={()=>setView("audit")}>Full trail</button></div><p className="panel-intro">Actual workspace events, decisions and receiver outcomes.</p><div className="activity-list">{overview.recent_audit.slice(0,4).map((e,i)=><div key={i}><Icon name={e.action.includes("delivered")?"check":e.action.includes("retry")?"retry":e.action.includes("dead_letter")?"alert":"clock"} size={19}/><span><strong>{activity(e.action)}</strong><small>{e.actor||"System"}</small></span><time>{moment(e.created_at)}</time></div>)}</div></section>
              </div>
            </>}
            {view === "approvals" && (
              <section className="panel">
                <div className="panel-heading">
                  <h2>
                    Approval queue<span>{overview.pending_approvals}</span>
                  </h2>
                  <label className="search-box">
                    <Icon name="search" size={14} />
                    <input
                      aria-label="Search approval queue"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Find an order or customer…"
                    />
                  </label>
                </div>
                {approvals.length ? (
                  <OrderTable values={approvals} approval onOpen={openOrder} />
                ) : (
                  <Empty
                    title="The queue is clear."
                    body="No matching order is waiting for a decision."
                  />
                )}
                <div className="policy-strip">
                  <Icon name="shield" size={15} />
                  <p>
                    Orders over{" "}
                    {integrations[0]
                      ? money(integrations[0].approval_threshold)
                      : "the limit"}{" "}
                    require a recorded approval. Approving creates a delivery
                    job; rejecting creates no delivery.
                  </p>
                </div>
              </section>
            )}
            {view === "deliveries" && (
              <section className="panel">
                <div className="panel-heading delivery-heading">
                  <h2>Delivery workspace</h2>
                  <label className="search-box">
                    <Icon name="search" size={14} />
                    <input
                      aria-label="Search deliveries"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Find an order…"
                    />
                  </label>
                </div>
                <div className="filter-tabs" aria-label="Filter deliveries">
                  {[
                    ["all", "All deliveries"],
                    ["delivered", "Delivered"],
                    ["retry_wait", "Retry scheduled"],
                    ["dead_letter", "Needs recovery"],
                  ].map(([key, label]) => (
                    <button
                      key={key}
                      className={deliveryFilter === key ? "selected" : ""}
                      onClick={() => setDeliveryFilter(key)}
                    >
                      {label}
                      <span>
                        {
                          orders.filter(
                            (o) =>
                              o.delivery_id &&
                              (key === "all" || o.delivery_state === key),
                          ).length
                        }
                      </span>
                    </button>
                  ))}
                </div>
                {deliveries.length ? (
                  <OrderTable values={deliveries} onOpen={openOrder} />
                ) : (
                  <Empty
                    title="No matching deliveries."
                    body="Approved or automatically accepted orders appear in this workspace."
                  />
                )}
                <div className="policy-strip">
                  <Icon name="retry" size={15} />
                  <p>
                    Up to three attempts per delivery cycle. A replay keeps the
                    delivery identifier and starts a new recorded cycle. The
                    reference receiver deduplicates accepted deliveries.
                  </p>
                </div>
              </section>
            )}
            {view === "integrations" && (
              <div className="integration-grid">
                <section className="panel integration-card">
                  <div className="panel-heading">
                    <h2>Signed order intake</h2>
                    <Badge
                      state={integrations[0]?.active ? "delivered" : "rejected"}
                    />
                  </div>
                  {integrations[0] && (
                    <div className="integration-content">
                      <div className="integration-symbol">
                        <Icon name="plug" size={29} />
                      </div>
                      <h3>{integrations[0].name}</h3>
                      <p className="muted">
                        A single reference workflow. Every incoming event is
                        schema-checked, timestamped and signed.
                      </p>
                      <div className="endpoint">
                        <span>INCOMING WEBHOOK</span>
                        <code>
                          {window.location.origin +
                            "/hooks/" +
                            integrations[0].id}
                        </code>
                      </div>
                      <div className="endpoint">
                        <span>OUTGOING TARGET · LOCAL REFERENCE ONLY</span>
                        <code>{receiverUrl}</code>
                      </div>
                      <div className="integration-facts">
                        <span>
                          <Icon name="shield" size={14} />
                          HMAC-SHA256 verification
                        </span>
                        <span>
                          <Icon name="check" size={14} />
                          Event-ID deduplication
                        </span>
                        <span>
                          <Icon name="lock" size={14} />
                          Runtime secrets encrypted at rest
                        </span>
                      </div>
                      {isOwner && (
                        <div className="secret-controls">
                          <button
                            className="button secondary"
                            onClick={() => {
                              if (revealed) setRevealed(null);
                              else
                                void action(async () => {
                                  const result = await post<{ secret: string }>(
                                    "/integrations/" +
                                      integrations[0].id +
                                      "/reveal-inbound",
                                  );
                                  setRevealed(result.secret);
                                }, "Inbound signing key revealed for this session only.");
                            }}
                          >
                            <Icon name="key" size={13} />
                            {revealed
                              ? "Hide signing key"
                              : "Reveal inbound signing key"}
                          </button>
                          {revealed && (
                            <div className="secret-reveal">
                              <code>{revealed}</code>
                              <p>
                                Runtime secret. Keep it out of Git and shared
                                screenshots.
                              </p>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </section>
                <section className="panel policy-card">
                  <div className="panel-heading">
                    <h2>Approval policy</h2>
                    <span className="tiny-label">NEW EVENTS</span>
                  </div>
                  <form onSubmit={configureIntegration}>
                    <label>
                      Auto-dispatch limit
                      <span className="amount-input">
                        <b>USD</b>
                        <input
                          aria-label="Auto-dispatch limit in USD"
                          inputMode="decimal"
                          value={threshold}
                          onChange={(e) => setThreshold(e.target.value)}
                          disabled={!isOwner}
                        />
                      </span>
                    </label>
                    <p>
                      Higher-value orders wait for an operator or owner.
                      Existing approvals are unchanged when the limit changes.
                    </p>
                    <label className="toggle-label">
                      <input
                        type="checkbox"
                        checked={intakeActive}
                        onChange={(e) => setIntakeActive(e.target.checked)}
                        disabled={!isOwner}
                      />
                      <span>
                        Accept new incoming events
                        <small>
                          Pausing intake does not cancel queued deliveries.
                        </small>
                      </span>
                    </label>
                    {isOwner ? (
                      <button className="button primary" disabled={mutating}>
                        Save intake settings
                      </button>
                    ) : (
                      <div className="viewer-note">
                        <Icon name="lock" size={14} />
                        Only an owner can change integration settings.
                      </div>
                    )}
                  </form>
                  <div className="reference-note">
                    <Icon name="info" size={15} />
                    <p>
                      The receiver is a separate local HTTP service with
                      deliberate synthetic failure scenarios. No Shopify,
                      Stripe, email or payment provider is connected.
                    </p>
                  </div>
                </section>
              </div>
            )}
            {view === "audit" && (
              <section className="panel">
                <div className="panel-heading">
                  <h2>
                    Recorded actions<span>{events.length}</span>
                  </h2>
                  <label className="search-box">
                    <Icon name="search" size={14} />
                    <input
                      aria-label="Search audit trail"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Filter action or actor…"
                    />
                  </label>
                </div>
                <div className="audit-list">
                  {events
                    .filter((event) =>
                      (event.action + " " + (event.actor || "System"))
                        .toLowerCase()
                        .includes(search.toLowerCase()),
                    )
                    .map((event, index) => (
                      <article key={event.id || index}>
                        <span className="audit-icon">
                          <Icon
                            name={
                              event.action.includes("member")
                                ? "people"
                                : event.action.includes("order")
                                  ? "box"
                                  : "relay"
                            }
                            size={17}
                          />
                        </span>
                        <div>
                          <h3>{activity(event.action)}</h3>
                          <p>
                            {event.actor || "System"}
                            {event.entity_id && (
                              <>
                                {" "}
                                · <code>{short(event.entity_id)}</code>
                              </>
                            )}
                          </p>
                          <details>
                            <summary>Recorded details</summary>
                            <pre>{JSON.stringify(event.detail, null, 2)}</pre>
                          </details>
                        </div>
                        <time>{moment(event.created_at)}</time>
                      </article>
                    ))}
                </div>
                <div className="policy-strip">
                  <Icon name="lock" size={14} />
                  <p>
                    The application database role can append audit events, but
                    cannot update or delete them. Database administrators remain
                    outside that guarantee.
                  </p>
                </div>
              </section>
            )}
            {view === "team" && (
              <section className="panel">
                <div className="panel-heading">
                  <h2>
                    Workspace members<span>{members.length}</span>
                  </h2>
                  {isOwner && (
                    <button
                      className="button primary small"
                      onClick={() => setTeamModal(true)}
                    >
                      <Icon name="plus" size={13} />
                      Add local member
                    </button>
                  )}
                </div>
                <div className="team-list">
                  {members.map((member) => (
                    <article key={member.id}>
                      
                      <div>
                        <h3>
                          {member.display_name}
                          {member.id === identity.user.id && <small>You</small>}
                        </h3>
                        <p>{member.email}</p>
                      </div>
                      {isOwner ? (
                        <select
                          aria-label={"Role for " + member.display_name}
                          value={member.role}
                          onChange={(e) =>
                            void action(
                              () =>
                                patch("/team/" + member.id, {
                                  role: e.target.value,
                                }),
                              "Workspace role updated.",
                            )
                          }
                          disabled={mutating}
                        >
                          <option value="owner">Owner</option>
                          <option value="operator">Operator</option>
                          <option value="viewer">Viewer</option>
                        </select>
                      ) : (
                        <span className={"role-pill " + member.role}>
                          {member.role}
                        </span>
                      )}
                    </article>
                  ))}
                </div>
                <div className="role-explainer">
                  <div>
                    <Icon name="key" />
                    <strong>Owner</strong>
                    <p>Manage members, policies and workflow actions.</p>
                  </div>
                  <div>
                    <Icon name="shield" />
                    <strong>Operator</strong>
                    <p>Approve, reject and recover deliveries.</p>
                  </div>
                  <div>
                    <Icon name="search" />
                    <strong>Viewer</strong>
                    <p>Inspect workspace data and export evidence.</p>
                  </div>
                </div>
              </section>
            )}
          </>
        )}
        <footer className="page-footer">
          <span>
            <Icon name="shield" size={12} />
            Workspace-scoped data · Server-enforced permissions
          </span>
          <span>Local reference · No payment execution</span>
        </footer>
      </main>
      {detailId && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeDetail();
          }}
        >
          <section
            ref={modalRef}
            className="order-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Order review"
          >
            <header>
              <div>
                <p className="eyebrow">ORDER WORKSPACE</p>
                <h2>{detail?.order_number || "Loading order…"}</h2>
              </div>
              <button aria-label="Close order review" onClick={closeDetail}>
                <Icon name="close" size={19} />
              </button>
            </header>
            {error && (
              <div className="alert error modal-alert" role="alert">
                <Icon name="alert" size={15} />
                {error}
              </div>
            )}
            {!detail ? (
              <div className="loading-panel">Loading the current order…</div>
            ) : (
              <>
                <div className="order-summary">
                  
                  <span>
                    <strong>{detail.customer}</strong>
                    <small>Received {moment(detail.created_at)}</small>
                  </span>
                  <div>
                    <strong>{money(detail.amount_cents)}</strong>
                    <Badge
                      state={
                        detail.delivery?.state && detail.status === "queued"
                          ? detail.delivery.state
                          : detail.status
                      }
                    />
                  </div>
                </div>
                <div className="order-modal-body">
                  <div className="detail-meta">
                    <span>
                      Event identifier<code>{detail.external_id}</code>
                    </span>
                    <span>
                      Reference scenario
                      <strong>
                        {detail.scenario === "permanent"
                          ? "Deliberate receiver failure"
                          : detail.scenario === "transient"
                            ? "Fails twice, then recovers"
                            : "Successful receiver"}
                      </strong>
                    </span>
                  </div>
                  {detail.status === "pending_approval" && (
                    <section className="decision-box">
                      <h3>A recorded decision is required.</h3>
                      <p>
                        This order is above the auto-dispatch limit. No delivery
                        exists until it is approved.
                      </p>
                      {canOperate ? (
                        <>
                          <label>
                            Review note
                            <textarea
                              aria-label="Review note"
                              maxLength={240}
                              minLength={3}
                              value={note}
                              onChange={(e) => setNote(e.target.value)}
                              placeholder="Record the reason for your decision…"
                            />
                          </label>
                          <div className="decision-actions">
                            <button
                              className="button danger"
                              disabled={mutating || note.trim().length < 3}
                              onClick={() => void decide("rejected")}
                            >
                              Reject order
                            </button>
                            <button
                              className="button primary"
                              disabled={mutating || note.trim().length < 3}
                              onClick={() => void decide("approved")}
                            >
                              <Icon name="check" size={14} />
                              Approve & dispatch
                            </button>
                          </div>
                        </>
                      ) : (
                        <div className="viewer-note">
                          <Icon name="lock" size={14} />
                          Your role can inspect this order but cannot approve
                          it.
                        </div>
                      )}
                    </section>
                  )}
                  {detail.approval && (
                    <section className="decision-record">
                      <Badge state={detail.approval.decision} />
                      <p>{detail.approval.note}</p>
                      <small>
                        {detail.approval.reviewer} ·{" "}
                        {moment(detail.approval.created_at)}
                      </small>
                    </section>
                  )}
                  {detail.delivery && (
                    <section className="delivery-detail">
                      <div className="section-title">
                        <h3>Delivery trail</h3>
                        <span>
                          Cycle {detail.delivery.generation} ·{" "}
                          {detail.delivery.attempts}/3 attempts
                        </span>
                      </div>
                      {detail.delivery.receipt && (
                        <div className="receipt" role="status" aria-live="polite">
                          <Icon name="check" size={14} />
                          <span>
                            Receiver confirmed
                            <code>{detail.delivery.receipt}</code>
                          </span>
                        </div>
                      )}
                      {detail.delivery.last_error && (
                        <p className="delivery-error">
                          <Icon name="alert" size={14} />
                          {detail.delivery.last_error}
                        </p>
                      )}
                      <div className="attempt-list">
                        {detail.attempts.map((attempt, index) => (
                          <div key={index}>
                            <span
                              className={"attempt-dot " + attempt.outcome}
                            />
                            <span>
                              Cycle {attempt.generation} · Attempt{" "}
                              {attempt.attempt}
                              <small>
                                {moment(attempt.created_at)} ·{" "}
                                {attempt.duration_ms} ms
                              </small>
                            </span>
                            <b>
                              {attempt.http_status
                                ? "HTTP " + attempt.http_status
                                : "No response"}
                            </b>
                            <Badge state={attempt.outcome} />
                          </div>
                        ))}
                      </div>
                      {detail.delivery.state === "dead_letter" &&
                        canOperate && (
                          <div className="recovery-box">
                            <h4>Repair the target, then replay.</h4>
                            <p>
                              This sample deliberately fails at the local
                              receiver. Repairing changes only that receiver's
                              synthetic fault. Replay then starts a new delivery
                              cycle.
                            </p>
                            <div>
                              <button
                                className="button secondary"
                                disabled={mutating}
                                onClick={() =>
                                  void action(
                                    () =>
                                      post(
                                        "/deliveries/" +
                                          detail.delivery!.id +
                                          "/recover-reference",
                                      ),
                                    "Local reference receiver repaired. Replay the delivery when ready.",
                                  )
                                }
                              >
                                Repair reference receiver
                              </button>
                              <button
                                className="button primary"
                                disabled={mutating}
                                onClick={() =>
                                  void action(
                                    () =>
                                      post(
                                        "/deliveries/" +
                                          detail.delivery!.id +
                                          "/replay",
                                      ),
                                    "Delivery replay queued with the original idempotency key.",
                                  )
                                }
                              >
                                <Icon name="retry" size={14} />
                                Replay delivery
                              </button>
                            </div>
                          </div>
                        )}
                    </section>
                  )}
                  <section className="order-timeline">
                    <h3>Recorded activity</h3>
                    {detail.timeline.map((event, index) => (
                      <div key={index}>
                        <span />
                        <p>
                          <strong>{activity(event.action)}</strong>
                          <small>
                            {event.actor || "System"} ·{" "}
                            {moment(event.created_at)}
                          </small>
                        </p>
                      </div>
                    ))}
                  </section>
                </div>
              </>
            )}
          </section>
        </div>
      )}
      {teamModal && (
        <div className="modal-backdrop">
          <section
            ref={modalRef}
            className="member-modal"
            role="dialog"
            aria-modal="true"
            aria-label="Add local member"
          >
            <header>
              <h2>Add a local member</h2>
              <button
                aria-label="Close member form"
                onClick={() => setTeamModal(false)}
              >
                <Icon name="close" size={18} />
              </button>
            </header>
            {error && (
              <div className="alert error modal-alert" role="alert">
                <Icon name="alert" size={15} />
                {error}
              </div>
            )}
            <p>
              This creates a local account immediately. No invitation email is
              sent.
            </p>
            <form onSubmit={addMember}>
              <label>
                Name
                <input name="name" required minLength={2} maxLength={70} />
              </label>
              <label>
                Email
                <input name="email" type="email" required maxLength={120} />
              </label>
              <label>
                Local account password
                <input
                  name="password"
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={12}
                  maxLength={128}
                />
              </label>
              <label>
                Workspace role
                <select name="role" defaultValue="viewer">
                  <option value="viewer">Viewer</option>
                  <option value="operator">Operator</option>
                  <option value="owner">Owner</option>
                </select>
              </label>
              <button className="button primary" disabled={mutating}>
                Create local account
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}

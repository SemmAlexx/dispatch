# Dispatch

**Current release: [Dispatch 1.2.0](https://github.com/SemmAlexx/dispatch/releases/tag/v1.2.0).** Operations control room: required approval notes, durable delivery attempts and independent receiver receipts. [Current product captures](https://semmalexx.github.io/dispatch/) · [Design checks](design-qa.md) · [Name and compatibility](docs/NAME_CHANGE.md).

The full application runs locally. Public pages contain actual captures and a clearly labelled historical 1.0 recording. One fixed synthetic order-to-fulfillment workflow and local receiver. No external connector, arbitrary outbound target, hosted authentication, billing or public production deployment. Reference limits are documented.


**Local product release 1.2** · [Watch the real product](https://semmalexx.github.io/dispatch/) · [Download release](https://github.com/SemmAlexx/dispatch/releases/tag/v1.2.0) · [User guide](docs/USER_GUIDE.md) · [Released scope](docs/RELEASE_SCOPE.md)

The public walkthrough contains actual screens and a real local recording. Install the full application on your own machine with the prerequisite check, installer and launcher in the user guide.

**Operations, with a clear trail.** A real PostgreSQL application for signed order
intake, human approval and durable webhook delivery, with separate company
workspaces, authenticated users and server-enforced roles.

**React · TypeScript · FastAPI · PostgreSQL RLS · Argon2id · AES-GCM · HMAC-SHA256**

![Actual Dispatch overview after seven signed synthetic order events](docs/images/overview.png)

Original reference project by [SemmAlexx](https://github.com/SemmAlexx), MIT licensed.
All included companies, accounts and order amounts are synthetic. The app executes
no payments. This is a working portfolio implementation, not client work or a
claim of an operated production SaaS. [Market context and actual job budgets](docs/MARKET_FIT.md).

## What runs end to end

- **Authentication:** register a company workspace, sign in/out, use HttpOnly
  sessions with CSRF/origin checks, and provision local member accounts. Passwords
  use Argon2id; roles are read from current membership state.
- **Workspace isolation:** PostgreSQL row-level policies cover business records,
  with a non-owner, non-superuser, `NOBYPASSRLS` application role. Owner, operator
  and viewer permissions are checked server-side.
- **Signed intake:** HMAC/timestamp verification and strict schemas accept an event
  once per workspace/event identifier. Repeated identical events reuse the order;
  conflicting data for the same event identifier is rejected.
- **Approval gate:** orders above a configured USD limit wait for an owner/operator
  decision and note. Approval and its outbox job commit together. Rejection creates
  no delivery; concurrent decisions cannot create two jobs.
- **Durable delivery:** PostgreSQL row claims, leases, bounded retries, dead letters,
  replay cycles and recorded HTTP outcomes. A separate actual HTTP receiver keeps
  its own durable idempotency receipts.
- **Inspection:** dashboard counts from the database, individual order timelines,
  attempt histories, workspace JSON export, member roles and an audit trail the
  application database role can append but cannot edit/delete.

The included receiver is a **local reference service**, with explicit success,
temporary-failure and permanent-failure scenarios. It is not a Shopify, Stripe,
email or payment integration. Repairing its synthetic fault and replaying the
delivery is a real HTTP/queue operation, not a simulated UI state change.

## A failure case worth inspecting

The native test kills the sender **after the receiver durably accepts an order but
before the sender records the response**. On restart, the expired lease is recovered
and the stable idempotency key returns the original receipt. The receiver effect
is not repeated. This demonstrates at-least-once delivery with an idempotent target;
it does not promise exactly-once effects for arbitrary external APIs.

![Actual approval, operator note and receiver confirmation](docs/images/approval-receipt.png)

## Run locally

Verified with Python **3.13.7**, Node.js **26.7.0**, npm 11 and PostgreSQL **19.0**
on macOS / Apple Silicon. The backend also has a PostgreSQL-backed Linux CI workflow.
Use an installed PostgreSQL toolchain containing `initdb`, `pg_ctl` and `postgres`;
[Postgres.app](https://postgresapp.com/) is one macOS option.

```bash
git clone https://github.com/SemmAlexx/dispatch.git
cd dispatch
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.lock
npm --prefix frontend ci
npm --prefix frontend run build
```

Initialize a **private new cluster**, using your PostgreSQL bin directory. For a
Postgres.app 19 installation, the command is:

```bash
.venv/bin/python scripts/local_postgres.py start \
  --bin /Applications/Postgres.app/Contents/Versions/19/bin
.venv/bin/python scripts/run_demo.py
```

Open **http://127.0.0.1:8796**. Choose **Create an account**, create your workspace,
then choose **Load sample orders**. No shared/default account password is published.
Local members can be provisioned under **Team & access**; no invitation email is sent.

If PostgreSQL tools are already on PATH, omit `--bin`. Otherwise supply the actual
bin directory for your installation. The helper creates only its own `.opsrelay/`
cluster on **127.0.0.1:55439**, generates private database credentials and a restricted
application role, and never resets an existing database. It does not install
PostgreSQL or modify a system cluster. Default app/receiver ports are **8796/8797**;
initial setup exposes port options through `--help`.

The launcher owns both HTTP processes. Ctrl+C stops them cleanly while PostgreSQL
and workspace data remain available for restart. To stop this private cluster:

```bash
.venv/bin/python scripts/local_postgres.py stop \
  --bin /Applications/Postgres.app/Contents/Versions/19/bin
```

Secrets/configuration, PostgreSQL files and receiver receipts live in ignored
`.opsrelay/`. Back up the database **together with its matching master key and
private configuration**. If integrations exist and the key is missing, startup
fails without silently generating a replacement. Do not commit this directory.

## Inspect the evidence

- [Demo walkthrough and real desktop/mobile captures](docs/DEMO.md)
- [Architecture, transaction boundaries and API](docs/ARCHITECTURE.md)
- [Verification record](docs/VERIFICATION.md) and [native crash-recovery receipt](docs/evidence/native-runtime.json)
- [Actual synthetic workspace export](docs/evidence/workspace-export.json)
- [Operational handover](docs/OPERATIONS.md)
- [Dependency/license review](docs/THIRD_PARTY.md)

The initial seven-event sample reaches **7 orders, 4 approvals waiting, 2 deliveries
confirmed and 1 dead letter** after retries settle. The transient target returns
HTTP **503, 503, 200**; the permanent fault stops after **503, 503, 503**. Later
approvals/replays update those real counts. Included dollar amounts are synthetic
order values, not revenue or charges.

## Verify a checkout

`pytest` runs nine standalone crypto/key checks without a database. The complete
suite needs an explicitly configured local admin connection so it can create and
drop **only randomly named disposable test databases/roles**. See
[the test setup](docs/VERIFICATION.md#repeat-the-full-checks). Recorded results:
**27 backend checks, including the native process-crash scenario, and 14 Chromium
browser scenarios passed**. TypeScript and production build passed.

```bash
.venv/bin/python -m pytest -q
npm --prefix frontend run check
npm --prefix frontend run build
```

Database checks are explicitly skipped if the private test-admin configuration is
absent; that is not a full verification run. CI supplies an isolated PostgreSQL
service and runs the backend checks against it. Browser checks use real sandboxed
Chromium and a fresh two-company database, with no test retries.

## Boundaries

This release is a local reference application: no public hosting, TLS termination,
email verification/password recovery, MFA, subscription billing, generic workflow
builder, arbitrary outbound targets or external provider connectors. It supports
one fixed order-to-fulfillment workflow and USD order amounts. The API binds to
loopback; production authentication/deployment needs a separate review.

Viewer is read-only, operator handles review/recovery, and owner additionally
manages local accounts and intake settings. Pausing intake rejects incoming events
but does not cancel deliveries already queued. Role changes apply to existing
sessions; a workspace must retain an owner.

The order list/export is capped at the latest 100 orders, audit listing/export at
200 events, and each queue cycle makes at most three dispatch attempts. This is
not a large-scale load/SLA benchmark. POSIX process/file-lock behavior is used;
Windows is not supported. [Security scope](SECURITY.md).

## License

Original code and synthetic demonstration materials: [MIT](LICENSE).
Dependencies retain their own licenses, including LGPL-3.0 for separately installed
psycopg distributions. PostgreSQL, Node, Chromium and their binaries are not
redistributed in this repository.

# Architecture and trust boundaries

```mermaid
flowchart LR
  B[React / authenticated browser] --> A[FastAPI / role and workspace checks]
  S[Signed incoming order] --> H[HMAC + timestamp + schema]
  H --> P[(PostgreSQL / business-record RLS)]
  A --> P
  P --> G[Approval gate]
  G --> O[Transactional outbox]
  O --> W[Lease-based worker / SKIP LOCKED]
  W --> R[Signed local HTTP receiver]
  R --> D[(Separate SQLite idempotency receipts)]
  W --> P
  P --> E[Audit / attempt histories / real counts]
  E --> B
```

## Authentication and companies

Passwords use Argon2id with 19 MiB memory, two iterations and one lane. Random
session tokens are stored by hash; cookies are HttpOnly and SameSite Strict, with
eight-hour expiry. A session-bound CSRF token and matching Origin are required for
authenticated writes. Local HTTP uses a non-Secure cookie deliberately; this is
not a public HTTPS deployment configuration. Login failures are bounded per
IP/email key. Email verification, recovery and MFA are not included.

The server obtains user identity from the session and checks membership for the
requested workspace. It never trusts a role from the browser. Roles are read from
current membership state. PostgreSQL transactions set local workspace/user context;
RLS protects integrations, orders, approvals, deliveries, attempts, audit, workspaces
and memberships. Composite foreign keys also prevent cross-workspace order/
integration references. The application role is a non-owner, NOSUPERUSER,
NOBYPASSRLS role without schema-creation rights.

Global user/session tables serve authentication. Internal routing registries contain
identifiers only, allowing the trusted worker to open a separate scoped transaction
for each company. These are not exposed as a company directory. RLS is defense
against missing business-record filters under the correct trusted server context;
it is not isolation from a compromised application server, master key or database
administrator.

## Ingress and decisions

The HMAC covers `timestamp + '.' + raw request body`, with a five-minute clock
window and constant-time comparison. The payload is schema-validated, then
canonicalized for a digest. A workspace/event-identifier transaction lock and
unique constraint ensure concurrent repeats create one order and one initial
outbox job. Different data under the same identifier returns a conflict.

Above-threshold orders enter `pending_approval`. A row lock protects the review
transition. Decision, review note, resulting state, audit entry and approved
delivery job commit in one database transaction. Rejection creates no job.
Existing decisions are not rewritten by a later threshold change.

## Delivery and recovery

The worker claims a due row with `FOR UPDATE SKIP LOCKED`, reserves its attempt
number and stores a 15-second lease plus claim token. The transaction commits
**before** HTTP. An outgoing request has a 2.5-second timeout and signs the actual
payload. Completion updates require the same current claim token/state, preventing
an obsolete worker result from overwriting a newer claim.

The target URL is the configured loopback reference receiver, not a user-supplied
URL. Redirects and environment proxies are disabled. Success requires a small,
structured receipt with the matching delivery identifier. Failure schedules the
next attempt after one/three seconds, then enters the dead-letter state at three
attempts. Replay starts a new cycle while retaining old attempt rows and the same
delivery/idempotency identifier. It does not erase failed attempts.

Expired claims record a `lease_expired` attempt before retry/dead-letter handling.
This means a reserved attempt interrupted by a crash has no known HTTP outcome;
it is not mislabeled an HTTP failure or a confirmed delivery. The worker can run
alongside another claimant without assigning the same active row twice.

The reference receiver commits its own receipt/effect in SQLite independently of
the sender. A repeated accepted key returns that receipt without repeating the
effect; a different body under the same key conflicts. The native test deliberately
kills the sender after this independent commit and proves recovery. That proves
the reference target's idempotency contract, not exactly-once behavior of every
external service.

## Runtime secrets and audit

Integration secrets use AES-256-GCM with random nonces and integration/direction
bound associated data. The matching key lives in a private local file; creation is
locked across app/receiver startup. Existing integrations cannot silently receive a
replacement key if it is missing. A database dump alone does not contain plaintext
integration keys; an attacker with the application's key/configuration remains
outside that protection. Database credentials are private configuration, not KMS.

Audit rows are append-only for the application database role: UPDATE/DELETE are
revoked. Database administrators retain power to alter data; no cryptographic or
regulatory tamper-proof guarantee is claimed. Secret revelation is owner-only,
CSRF-protected and records an audit action without the secret value.

## Selected API

| Endpoint | Access / effect |
| --- | --- |
| `POST /api/auth/register`, `/login` | Local account/session creation |
| `POST /api/auth/logout` | Revoke current session |
| `GET /api/session` | Current identity, memberships and CSRF token |
| `GET /api/overview`, `/orders`, `/orders/{id}` | Workspace-scoped inspection |
| `POST /hooks/{integration}` | HMAC-authenticated order ingress |
| `POST /api/orders/{id}/decision` | Owner/operator approval or rejection |
| `POST /api/deliveries/{id}/replay` | Owner/operator dead-letter replay |
| `POST /api/deliveries/{id}/recover-reference` | Repair only the synthetic receiver fault |
| `GET /api/integrations` | Inspect this workspace's integration list |
| `PATCH /api/integrations/{id}` | Owner settings change |
| `POST /api/integrations/{id}/reveal-inbound` | Owner-only runtime key revelation |
| `GET/POST /api/team`, `PATCH /api/team/{id}` | Inspect / owner account and role management |
| `GET /api/audit`, `/export` | Current workspace audit / JSON export |
| `POST /api/demo/events` | Signed HTTP submission of seven synthetic examples |

`/api/openapi.json` provides the complete machine-readable contract. JSON/stream
bodies are capped at 64 KiB, validation errors do not echo passwords/payloads, SQL
uses bound values, and React renders data as text. This is not a hardened public
ingestion or authentication service.

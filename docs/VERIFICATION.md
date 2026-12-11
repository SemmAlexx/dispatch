# Verification record

Recorded **2026-12-10** with Python **3.13.7**, Node.js **26.7.0**, PostgreSQL
**19.0**, Playwright **1.64.1** and sandboxed Chromium **156.0.8078.4** on macOS /
Apple Silicon. A real PostgreSQL cluster, restricted application role and separate
actual HTTP receiver were used. SQLite is only the reference target's independent
receipt store; it is not the application's business database.

## Backend: 27 passed

The complete suite runs **26 contract checks plus one native multi-process
scenario**. Contract coverage includes:

- Modified/stale/invalid webhook signatures and malformed signed payloads.
- Argon2 password handling; randomized authenticated encryption, purpose binding,
  private key permissions and missing-key behavior.
- Real PostgreSQL RLS without business-record WHERE filters; no-context denial;
  composite cross-company foreign-key rejection; API workspace/header isolation.
- Eight concurrent duplicate ingestions creating one order/outbox row; concurrent
  review decisions creating one delivery; competing worker claims.
- Role and CSRF/origin enforcement, current role changes, last-owner protection
  including simultaneous demotions, session logout and login throttling.
- Database denial of audit UPDATE/DELETE; paused intake; secrets absent from read
  models; independent receiver receipt deduplication; streamed request-body limits.

No database checks silently substitute an in-memory/fake database.

## Native failure and restart scenario

The native test starts actual app/receiver processes and a fresh isolated
PostgreSQL database. It loads seven signed events, verifies **503 → 503 → 200**,
dead-letter handling and recovery/replay, approval/rejection, viewer denial and
separate-company access boundaries.

It then submits the explicit delayed-confirmation scenario. The receiver first
commits its accepted effect/receipt independently. The test kills the sender at
that point, restarts it, waits for the sending lease to expire, and confirms:

- The same original receiver receipt is returned.
- Attempt history records `lease_expired` followed by `delivered`.
- No repeated receiver effect is created.
- Sessions, decisions and audit history remain available.

[Machine-readable native receipt](evidence/native-runtime.json). This proves the
reference receiver contract; general external APIs may have different idempotency
semantics and are not certified by this test.

## Browser: 14 passed, no test retries

Real Chromium verifies sign-in and revocation on sign-out; signed example intake
and actual counts; operator review/receipt; rejection without delivery; recovery/
replay preserving prior attempts; viewer UI and forged API write denial; another
company's empty/isolated workspace; owner intake policy edits; reload/audit search/
actual export; last-owner protection; and layouts at **320, 390, 768 and 1440 px**.
Modal closing with Escape and no page/modal horizontal overflow are checked.
Unhandled page errors and external browser requests fail the suite.

The [images](DEMO.md) are captures from this workflow. Mobile checks use viewport
emulation, not physical devices. TypeScript check, Vite production build, hash-locked
Python installation, `pip check` and Python unused-import checks passed. The
Starlette/httpx test adapter emits a deprecation warning, left visible.

The single-command launcher was separately checked to start and stop both local
HTTP services cleanly. PostgreSQL remains separately managed so history is retained.

## Repeat the full checks

First initialize the private local cluster using the root README. Create a
**private test-admin file** from that local helper's generated settings:

```bash
.venv/bin/python - <<'PY'
from pathlib import Path
import json
directory = Path('.opsrelay')
config = json.loads((directory / 'config.json').read_text())
admin = config['database'] | {
    'user': 'opsrelay_admin',
    'dbname': 'postgres',
    'password': (directory / 'admin-password').read_text().strip(),
}
path = directory / 'test-admin.json'
path.write_text(json.dumps(admin))
path.chmod(0o600)
PY
OPSRELAY_TEST_ADMIN_CONFIG=.opsrelay/test-admin.json .venv/bin/python -m pytest -q
```

Tests accept only an explicitly configured loopback admin connection to `postgres`.
They create/drop their own randomly named `opsrelay_test_*` databases/roles; they
do not migrate or reset the working application database. Never point test tools
at a production database. Without this file, only nine standalone checks run and
database-dependent checks are explicitly skipped.

For browser checks, install Chromium once, then run from the repository root:

```bash
cd frontend
npx playwright install chromium
cd ..
OPSRELAY_TEST_ADMIN_CONFIG="$PWD/.opsrelay/test-admin.json" \
  npm --prefix frontend run test:e2e
```

The browser stack creates a fresh two-company database and private random local
accounts on ports 8916/8917. Credentials are never part of repository evidence.
The workflow in `.github/workflows/checks.yml` supplies a disposable PostgreSQL
service for Linux backend/type/build verification; it does not claim physical-
device or public deployment qualification.

## Limits of these checks

No production connector, public identity lifecycle, external customer dataset,
payment, billing, large-scale load, disaster-recovery/SLA or security certification
is claimed. The verified scope is this bounded reference workflow and its stated
failure semantics. All included order/account data is synthetic.

## Current 1.2 release

**Dispatch 1.2.0** uses a distinct working interface: Operations control room: required approval notes, durable delivery attempts and independent receiver receipts. Current captures come from the actual local application. [Paired design QA](../design-qa.md) and [implementation CI](https://github.com/SemmAlexx/dispatch/actions/runs/48826014870) record the observations; the original verification below remains historical evidence. The retained 1.0 video shows the earlier name/interface.

27 domain/contract checks and 14 browser scenarios passed on the implementation commit. One fixed synthetic order-to-fulfillment workflow and local receiver. No external connector, arbitrary outbound target, hosted authentication, billing or public production deployment. Reference limits are documented.

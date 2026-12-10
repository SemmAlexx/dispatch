# Local operational handover

## Processes and private files

The app and reference receiver run separately; `scripts/run_demo.py` starts/stops
both together. PostgreSQL is a private, separately managed cluster. Defaults are
app 8796, receiver 8797 and database 55439, all on loopback. The helper's existing
configuration is preserved on restart; keep its selected ports consistent.

`.opsrelay/config.json` contains private application connection parameters.
`master.key` is the matching encryption key; PostgreSQL files and the receiver's
SQLite receipts are also private runtime state. The directory and generated secret
files use private permissions. None belongs in Git, screenshots or a public archive.
Back up the matching database, key/configuration and receiver receipts together.
A missing key with existing integrations stops startup without replacement.

## Role responsibilities

| Role | Permitted work |
| --- | --- |
| Viewer | Read current company records and export them |
| Operator | Viewer actions, approval/rejection, recovery/replay and sample submission |
| Owner | Operator actions plus member provisioning, role and integration settings |

Members are provisioned as local accounts, not emailed invitations. Role changes
apply to existing sessions, and concurrent changes cannot remove the final owner.
There is no password recovery, MFA or deprovisioning workflow in this release.

## Delivery decisions

Before approving, inspect the order and enter a decision note. A decision is
recorded once; a second decision conflicts. Changing the threshold applies to new
orders and does not rewrite old decisions. Rejection creates no delivery.

For a dead letter, inspect all attempts and repair the target before replay. The
demo-specific repair action affects only the synthetic receiver's fault state.
Replay reuses the original payload/key and records a new cycle; it is not a new
business order. A still-failing target can dead-letter again. No payment is made.

Pausing intake rejects new/repeated incoming requests while existing outbox work
continues. It is not an emergency cancellation control. There is no cancel-after-
dispatch feature; ambiguous in-flight outcomes require the receiver's idempotency
contract and receipt inspection.

## Restart and recovery

Graceful shutdown allows the current bounded HTTP operation to finish. Abrupt
termination can leave a sending lease. After its 15-second expiry the worker
records the unknown result as `lease_expired` and either retries or dead-letters.
Do not manually mark an unknown delivery successful. The stable key lets the
reference receiver return an earlier accepted receipt without repeating its effect.

If the receiver is down, deliveries retry and can exhaust their cycle. Bring the
same receiver/data back before replay so idempotency receipts remain available.
The reference receiver and app share runtime secret lookup for this local setup;
real external adapters would need their own independent credential distribution.

## Scope for a real deployment

This repository is a tested reference core. A public service additionally needs
deployment-specific TLS/Secure-cookie handling, account lifecycle and verification,
external connector contracts, secret/key backup and rotation policy, observability,
retention/pagination, load qualification and an independent security review. None
of those is implied by the screenshots or automated checks here.

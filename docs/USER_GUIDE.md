# Dispatch 1.0 — user guide

A local multi-workspace order approval and delivery tool with signed intake, real PostgreSQL isolation, durable retries and an independent local receiver.

## Install and start

Requirements: Node.js 26.7+ and npm 11+, Python 3.13, PostgreSQL 19 tools. Use the source ZIP from the release, or clone the repository. Open a terminal in that project directory.

```sh
node scripts/product.mjs check --pg-bin /path/to/PostgreSQL/bin
node scripts/product.mjs install --pg-bin /path/to/PostgreSQL/bin
node scripts/product.mjs start --pg-bin /path/to/PostgreSQL/bin
```

Open **http://127.0.0.1:8796**. The installer restores the committed dependency locks and builds the original frontend/backend; it does not replace the backend with a browser simulation. First installation needs internet access. No paid provider account or runtime API key is required for the included synthetic examples. The launcher does not install or modify system-wide PostgreSQL/.NET services. Existing occupied ports are refused by the owned stack.

Use an existing PostgreSQL 19 bin directory in place of the placeholder. It can also be supplied with PRODUCT_PG_BIN; standard Homebrew/Postgres.app/Linux PostgreSQL 19 locations are detected when present. Use PRODUCT_PYTHON to select an installed Python 3.13 executable. The original detailed setup route remains in the root README. Supported/verified operating-system conditions are described in [VERIFICATION.md](VERIFICATION.md).

## Access

Create an account locally. No shared public password is embedded. Roles and workspace isolation apply to the real PostgreSQL-backed state.

## Complete the workflow

1. Create a local workspace or sign into a generated synthetic browser-test account.
2. Load signed sample orders and inspect approvals, confirmed deliveries and dead letters.
3. Record a review decision, inspect the independent receiver receipt and recover a failed delivery.
4. Review tenant-scoped audit/history and export workspace evidence.

## Stop, keep and recover work

Use Ctrl-C in the terminal that owns the app. Keep the private .opsrelay database, matching master key and configuration together. The launcher leaves its dedicated PostgreSQL cluster available after the HTTP processes stop. To stop it, run .venv/bin/python scripts/local_postgres.py stop --bin /path/to/PostgreSQL/bin. Never reset a database to resolve a missing key.

Retain private state outside Git and public releases. Do not delete or replace it to fix a startup error. Read the visible error, confirm required versions and free ports, then retry. The launcher never automatically resets a working database. After a crash, follow the existing recovery semantics in the root README and architecture record.

## Release boundary

One fixed synthetic order-to-fulfillment workflow and local receiver. No external connector, arbitrary outbound target, hosted authentication, billing or public production deployment. Reference limits are documented.

This is an original self-initiated product developed with AI assistance. Public examples are synthetic. No customer deployment, paid contract, customer usage or commercial outcome is claimed.

## Evidence and handover

[27 backend checks including native crash/restart, and 14 Chromium scenarios](VERIFICATION.md) are described with their actual conditions and limits. The public release walkthrough presents actual captures and a real local recording. It is separate from the locally installed application.

Read [release scope](RELEASE_SCOPE.md), [architecture](ARCHITECTURE.md), the root README and SECURITY.md before adapting the product to other environments. Application code and original synthetic examples use MIT; third-party packages keep their upstream licenses and notices.

## Current 1.2 release

**Dispatch 1.2.0** uses a distinct working interface: Operations control room: required approval notes, durable delivery attempts and independent receiver receipts. Current captures come from the actual local application. [Paired design QA](../design-qa.md) and [implementation CI](https://github.com/SemmAlexx/dispatch/actions/runs/48826014870) record the observations; the original verification below remains historical evidence. The retained 1.0 video shows the earlier name/interface.

27 domain/contract checks and 14 browser scenarios passed on the implementation commit. One fixed synthetic order-to-fulfillment workflow and local receiver. No external connector, arbitrary outbound target, hosted authentication, billing or public production deployment. Reference limits are documented.

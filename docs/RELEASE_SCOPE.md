# Dispatch 1.0 — released scope

## Delivered product

A local multi-workspace order approval and delivery tool with signed intake, real PostgreSQL isolation, durable retries and an independent local receiver.

This release completes the documented local workflow below. Version 1.0 identifies this declared scope, not unlimited features or production certification.

- Create a local workspace or sign into a generated synthetic browser-test account.
- Load signed sample orders and inspect approvals, confirmed deliveries and dead letters.
- Record a review decision, inspect the independent receiver receipt and recover a failed delivery.
- Review tenant-scoped audit/history and export workspace evidence.

## Installation and delivery

- Original application and backend, committed dependency locks, readable source and MIT application license.
- Prerequisite check, explicit installation/production build and local launch through `node scripts/product.mjs`.
- [User guide](USER_GUIDE.md), persistence/recovery notes, security boundary and architecture.
- Public release walkthrough using actual screenshots and a real local recording. No hosted backend is implied by that page.
- Source release archive with generated credentials, private workspaces, models, SDKs, node_modules, database files and build caches excluded.

## Acceptance and limits

The verification record documents 27 backend checks including native crash/restart, and 14 Chromium scenarios. Read [the actual record](VERIFICATION.md) for native/CI differences, bounded fixtures and retained limitations. Automated checks are not an independent audit or a guarantee for all possible inputs.

One fixed synthetic order-to-fulfillment workflow and local receiver. No external connector, arbitrary outbound target, hosted authentication, billing or public production deployment. Reference limits are documented.

Original self-initiated portfolio work developed with AI assistance. All public example data is synthetic; customer contracts, revenue and external deployment are not fabricated.

## Current 1.2 release

**Dispatch 1.2.0** uses a distinct working interface: Operations control room: required approval notes, durable delivery attempts and independent receiver receipts. Current captures come from the actual local application. [Paired design QA](../design-qa.md) and [implementation CI](https://github.com/SemmAlexx/dispatch/actions/runs/48826014870) record the observations; the original verification below remains historical evidence. The retained 1.0 video shows the earlier name/interface.

27 domain/contract checks and 14 browser scenarios passed on the implementation commit. One fixed synthetic order-to-fulfillment workflow and local receiver. No external connector, arbitrary outbound target, hosted authentication, billing or public production deployment. Reference limits are documented.

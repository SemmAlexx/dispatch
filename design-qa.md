# Dispatch · control room design QA

final result: passed

## Paired visual evidence

The autonomous target is `docs/design/selected-concept.png` (1488 × 1057). `comparison-final.jpg` and `comparison-focused.jpg` pair the actual native control room at 1487 CSS pixels with that reference, without resizing the interface. The navy horizontal masthead, white process stages, left approval rail, order ledger, recovery panel and event stream replace the earlier sidebar and KPI cards. Native comparison corrected table density and hierarchy. The operational panels start 14 pixels lower to retain the real workspace selector and complete status context. Seven actual rows and the synthetic-value footnote add height. These are deliberate P3 differences; no P0/P1/P2 visual issue remains in the inspected screens.

## Actual workflow checks

Signed sample intake created seven actual PostgreSQL-backed synthetic orders: four pending review, two delivered and one failed after three attempts. Approval without a note was disabled. A recorded owner note approved NS-1047; the independent local receiver returned HTTP 200 and an actual receipt. NS-1043 retained three HTTP 503 attempts, then a recorded repair and explicit replay produced cycle 2 / attempt 1 / HTTP 200. The failed attempts remained in the order history. Captures show these actual states, not generated interface content. The separate failed-delivery capture records the earlier pre-recovery state.

All six application views passed 320/390/768/1440 layout checks (24 combinations), plus the order dialog at 320, without document overflow. Final browser warning/error logs were empty. Modal evidence text was increased and darkened after native inspection; approved and recovered records were recaptured from the top, with order identifiers, notes, receipts and attempt history visible. Receipt changes are announced through a polite status region.

27 native backend tests passed, including process crash/restart, durable retries, idempotency, roles and workspace isolation. TypeScript and production build passed; npm audit reported zero vulnerabilities. Full existing Chromium regression is required before publication.

## Public presentation and dependencies

The public incident notebook is specific to this workflow and uses actual current screenshots. The historical 1.0 video is explicitly labelled with the former OpsRelay name and interface. The generated concept appears only as a design reference. Standard Phosphor React 2.1.10 icons (MIT) replace the previous handcrafted icons; the dependency inventory records this addition. Local application data, credentials, database files and receiver keys remain private and excluded.

## Scope

One synthetic local order-to-fulfilment workflow; no payment execution, external connector, unrestricted outbound target or hosted production service. PostgreSQL, API, worker and independent reference receiver run locally. The public page is evidence and installation guidance.

Public notebook native checks passed at 320/390/768/1440 pixels: no document overflow, all images loaded, copy-command confirmation visible, console warning/error logs empty.

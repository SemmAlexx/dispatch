# Actual workflow walkthrough

All companies, member identities and amounts below are original synthetic data.
The screenshots come from the running application using real PostgreSQL and a
separate HTTP reference receiver. Dashboard metrics are database queries.

1. Create a local account/workspace or sign into one you created. Choose **Load
   sample orders**. It sends seven actual HMAC-signed HTTP requests back through
   the ingress endpoint. Repeating the action reuses the event identifiers.
2. After retries settle, the overview shows **7 orders, 4 waiting, 2 delivered and
   1 needing recovery**. NS-1042 failed twice, then succeeded; NS-1043 stopped
   after three deliberate receiver failures.
3. Open **Approval queue → NS-1044** as an operator/owner. Record a note and choose
   **Approve & dispatch**. Inspect the receiver receipt and recorded decision.
4. Reject NS-1047 with a note. Its detail shows no delivery job.
5. Open **Deliveries → Needs recovery → NS-1043**. Inspect all three HTTP 503
   attempts. **Repair reference receiver** fixes only this local synthetic fault.
   **Replay delivery** creates a second cycle with the same delivery identifier.
   The old attempts remain, followed by the successful HTTP 200 attempt.
6. Sign in as a provisioned viewer. Inspection/export work; review, replay,
   integration policy changes and member management are denied by the server.
7. Create a separate company account. Its empty workspace does not expose the
   first company's orders, even when their identifiers or header are supplied.
8. Search **Audit trail**, reload and download **Export workspace**. Its JSON is
   the current authenticated company's actual records.

## Review and delivery confirmation

![Actual operator approval note and durable receiver receipt](images/approval-receipt.png)

## A real recovery state

![Actual dead-letter order with three recorded HTTP 503 attempts](images/recovery.png)

## Integration policy

This capture changes the auto-dispatch limit to USD 1,200 and resumes intake.
The signing key stays hidden. Pausing intake does not cancel previously queued work.

![Actual integration endpoints and approval policy controls](images/integrations.png)

## Mobile operations workspace

390-pixel Chromium viewport emulation, not a physical-device certification.
This capture occurs after the recorded review/replay actions, so counts differ
from the initial seven-event overview.

<img src="images/mobile.png" width="390" alt="Actual Dispatch mobile workspace after approval and recovery actions">

[The actual exported workspace](evidence/workspace-export.json) retains the later
recorded states and audit actions. [Native recovery evidence](evidence/native-runtime.json)
separately records the sender-crash/idempotency scenario.

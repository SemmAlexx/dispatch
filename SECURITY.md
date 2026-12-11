# Reference environment security scope

Dispatch binds to loopback and is not published as a public service. Keep private
runtime files out of Git. The app uses hashed sessions/passwords, CSRF/origin
checks, current roles, business-record RLS, composite tenant keys, signed webhook
bodies and bounded requests. These controls are tested, not a security certification.

Integration keys are encrypted in PostgreSQL using a matching local AES-GCM key.
That key and database connection configuration remain application-side secrets;
access to both defeats this at-rest boundary. Missing-key startup does not generate
a replacement for existing integrations. Preserve matching backups.

RLS runs under a restricted application role. The trusted server sets transaction
context; a compromised server or database administrator is outside that boundary.
Audit records cannot be updated/deleted by the application role; this does not make
them cryptographically or legally tamper-proof.

The receiver is a separate local reference target with deliberate fault scenarios.
No real payment or messaging provider is connected. Exactly-once behavior of
arbitrary external systems, large-scale load handling, public account lifecycle
and production availability have not been certified.

For a vulnerability, avoid posting credentials, private runtime configuration,
customer payloads or a live exploit publicly. Use private reporting when available,
or request a private contact route with a minimal public issue.

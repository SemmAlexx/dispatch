import re
import threading
import time
import httpx
from .db import new_id
from .domain import canonical
from .security import signature
from .store import audit


class DeliveryWorker:
    def __init__(self, settings, store):
        self.settings, self.store = settings, store
        self.stopping = threading.Event()
        self.thread = threading.Thread(
            target=self.loop, daemon=True, name="opsrelay-deliveries"
        )

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=5)

    def claim(self, workspace_id):
        with self.store.database.transaction(workspace_id) as db:
            # Claims and recovery are serialized per row, never across a network call.
            expired = db.execute(
                "SELECT * FROM deliveries WHERE state='sending' AND lease_until<now() FOR UPDATE SKIP LOCKED"
            ).fetchall()
            for row in expired:
                db.execute(
                    "INSERT INTO delivery_attempts(id,workspace_id,delivery_id,generation,attempt,outcome,duration_ms) VALUES(%s,%s,%s,%s,%s,'lease_expired',0)",
                    (
                        new_id(),
                        workspace_id,
                        row["id"],
                        row["generation"],
                        row["attempts"],
                    ),
                )
                state = "dead_letter" if row["attempts"] >= 3 else "retry_wait"
                db.execute(
                    "UPDATE deliveries SET state=%s,claim_token=NULL,lease_until=NULL,next_attempt_at=now(),last_error='Worker lease expired before a result was recorded.',updated_at=now() WHERE id=%s",
                    (state, row["id"]),
                )
                if state == "dead_letter":
                    db.execute(
                        "UPDATE orders SET status='dead_letter',updated_at=now() WHERE id=%s",
                        (row["order_id"],),
                    )
                audit(
                    db,
                    workspace_id,
                    "delivery.lease_recovered",
                    row["id"],
                    detail={"attempt": row["attempts"], "state": state},
                )
            row = db.execute(
                "SELECT d.*,o.integration_id,o.order_number,o.customer,o.amount_cents,o.currency,o.scenario FROM deliveries d JOIN orders o ON o.id=d.order_id WHERE d.state IN ('queued','retry_wait') AND d.next_attempt_at<=now() AND d.attempts<3 ORDER BY d.next_attempt_at,d.created_at FOR UPDATE OF d SKIP LOCKED LIMIT 1"
            ).fetchone()
            if not row:
                return None
            claim = new_id()
            db.execute(
                "UPDATE deliveries SET state='sending',attempts=attempts+1,claim_token=%s,lease_until=now()+(%s*interval '1 second'),updated_at=now() WHERE id=%s",
                (claim, self.settings.lease_seconds, row["id"]),
            )
            return dict(row) | {"claim_token": claim, "attempts": row["attempts"] + 1}

    def dispatch(self, workspace_id, row):
        body = canonical(
            {
                "delivery_id": str(row["id"]),
                "order_id": str(row["order_id"]),
                "workspace_id": str(workspace_id),
                "order_number": row["order_number"],
                "customer": row["customer"],
                "amount_cents": row["amount_cents"],
                "currency": row["currency"],
                "scenario": row["scenario"],
            }
        )
        secret = self.store.integration_secret(
            workspace_id, row["integration_id"], "outbound"
        )
        stamp = str(int(time.time()))
        headers = {
            "Content-Type": "application/json",
            "X-Integration-ID": str(row["integration_id"]),
            "X-Delivery-ID": str(row["id"]),
            "X-OpsRelay-Timestamp": stamp,
            "X-OpsRelay-Signature": signature(secret, stamp, body),
            "Idempotency-Key": str(row["id"]),
        }
        started, status, receipt, error = time.monotonic(), None, None, None
        try:
            with httpx.Client(
                timeout=2.5, follow_redirects=False, trust_env=False
            ) as client:
                response = client.post(
                    self.settings.receiver_url, content=body, headers=headers
                )
            status = response.status_code
            if 200 <= status < 300:
                if len(response.content) > 4096:
                    raise ValueError
                value = response.json()
                if value.get("delivery_id") != str(row["id"]) or not re.fullmatch(
                    r"rcpt_[a-f0-9]{24}", value.get("receipt", "")
                ):
                    raise ValueError
                receipt = value["receipt"]
            else:
                error = f"Reference receiver returned HTTP {status}."
        except (httpx.HTTPError, ValueError, TypeError):
            error = "The local receiver timed out, was unreachable, or returned an invalid receipt."
        duration = round((time.monotonic() - started) * 1000)
        with self.store.database.transaction(workspace_id) as db:
            current = db.execute(
                "SELECT claim_token,state FROM deliveries WHERE id=%s FOR UPDATE",
                (row["id"],),
            ).fetchone()
            if (
                not current
                or str(current["claim_token"]) != row["claim_token"]
                or current["state"] != "sending"
            ):
                return
            outcome = (
                "delivered"
                if receipt
                else "retry_wait"
                if row["attempts"] < 3
                else "dead_letter"
            )
            db.execute(
                "INSERT INTO delivery_attempts(id,workspace_id,delivery_id,generation,attempt,http_status,outcome,duration_ms) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    new_id(),
                    workspace_id,
                    row["id"],
                    row["generation"],
                    row["attempts"],
                    status,
                    outcome,
                    duration,
                ),
            )
            delay = (
                self.settings.retry_delays[row["attempts"] - 1]
                if outcome == "retry_wait"
                else 0
            )
            db.execute(
                "UPDATE deliveries SET state=%s,receipt=%s,last_http_status=%s,last_error=%s,claim_token=NULL,lease_until=NULL,next_attempt_at=now()+(%s*interval '1 second'),updated_at=now() WHERE id=%s",
                (outcome, receipt, status, error, delay, row["id"]),
            )
            if outcome in {"delivered", "dead_letter"}:
                db.execute(
                    "UPDATE orders SET status=%s,updated_at=now() WHERE id=%s",
                    (outcome, row["order_id"]),
                )
            audit(
                db,
                workspace_id,
                "delivery." + outcome,
                row["id"],
                detail={
                    "attempt": row["attempts"],
                    "generation": row["generation"],
                    "http_status": status,
                    "duration_ms": duration,
                },
            )

    def loop(self):
        import logging

        while not self.stopping.is_set():
            try:
                with self.store.database.transaction() as db:
                    workspaces = db.execute(
                        "SELECT id FROM workspace_registry ORDER BY id"
                    ).fetchall()
                for workspace in workspaces:
                    if self.stopping.is_set():
                        break
                    row = self.claim(workspace["id"])
                    if row:
                        self.dispatch(workspace["id"], row)
            except Exception:
                # Never log connection strings, secrets or business payloads.
                logging.getLogger(__name__).error(
                    "Delivery worker could not complete a local cycle; an unfinished claim will recover after its lease."
                )
            self.stopping.wait(0.2)

from datetime import datetime, timedelta, timezone
import secrets
from psycopg.types.json import Jsonb
from .db import new_id
from .domain import DomainError, payload_digest
from .security import password_hash, password_matches, token_hash


def audit(db, workspace, action, entity=None, actor=None, detail=None):
    db.execute(
        "INSERT INTO audit_events(id,workspace_id,actor_id,action,entity_id,detail) VALUES(%s,%s,%s,%s,%s,%s)",
        (new_id(), workspace, actor, action, entity, Jsonb(detail or {})),
    )


class Store:
    def __init__(self, database, vault):
        self.database, self.vault = database, vault

    def create_workspace(self, name, email, password, workspace_name):
        user_id, workspace_id = new_id(), new_id()
        hashed = password_hash(password)
        with self.database.transaction(workspace_id, user_id) as db:
            if db.execute("SELECT 1 FROM users WHERE email=%s", (email,)).fetchone():
                raise DomainError("This email cannot be used for a new account.")
            db.execute(
                "INSERT INTO users(id,email,display_name,password_hash) VALUES(%s,%s,%s,%s)",
                (user_id, email, name, hashed),
            )
            db.execute("INSERT INTO workspace_registry VALUES(%s)", (workspace_id,))
            db.execute(
                "INSERT INTO workspaces(id,name) VALUES(%s,%s)",
                (workspace_id, workspace_name),
            )
            db.execute(
                "INSERT INTO memberships(workspace_id,user_id,role) VALUES(%s,%s,'owner')",
                (workspace_id, user_id),
            )
            self._integration(db, workspace_id)
            audit(db, workspace_id, "workspace.created", workspace_id, user_id)
        return user_id

    def _integration(self, db, workspace_id):
        integration_id = new_id()
        inbound, outbound = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO integrations(id,workspace_id,name,inbound_cipher,outbound_cipher) VALUES(%s,%s,'Order intake → Reference fulfillment',%s,%s)",
            (
                integration_id,
                workspace_id,
                self.vault.seal(inbound, integration_id + ":inbound"),
                self.vault.seal(outbound, integration_id + ":outbound"),
            ),
        )
        db.execute(
            "INSERT INTO hook_registry VALUES(%s,%s)", (integration_id, workspace_id)
        )
        return integration_id

    def login(self, email, password, key):
        with self.database.transaction() as db:
            db.execute(
                "INSERT INTO login_limits(key_hash) VALUES(%s) ON CONFLICT DO NOTHING",
                (key,),
            )
            limit = db.execute(
                "SELECT * FROM login_limits WHERE key_hash=%s FOR UPDATE", (key,)
            ).fetchone()
            recent = limit["window_start"] > datetime.now(timezone.utc) - timedelta(
                minutes=10
            )
            if recent and limit["failures"] >= 6:
                raise DomainError(
                    "Too many sign-in attempts. Try again in ten minutes.", 429
                )
            user = db.execute(
                "SELECT id,password_hash FROM users WHERE email=%s", (email,)
            ).fetchone()
            valid = password_matches(user["password_hash"] if user else None, password)
            if not valid:
                db.execute(
                    "UPDATE login_limits SET failures=%s,window_start=CASE WHEN %s THEN window_start ELSE now() END WHERE key_hash=%s",
                    ((limit["failures"] + 1) if recent else 1, recent, key),
                )
            else:
                db.execute("DELETE FROM login_limits WHERE key_hash=%s", (key,))
        if not valid:
            raise DomainError("Email or password is incorrect.", 401)
        return str(user["id"])

    def session(self, user_id):
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        with self.database.transaction(user_id=user_id) as db:
            db.execute("DELETE FROM sessions WHERE expires_at<now()")
            db.execute(
                "INSERT INTO sessions(token_hash,user_id,csrf_token,expires_at) VALUES(%s,%s,%s,now()+interval '8 hours')",
                (token_hash(token), user_id, csrf),
            )
        return token

    def principal(self, token):
        if not token or len(token) > 100:
            return None
        with self.database.transaction() as db:
            value = db.execute(
                "SELECT u.id,u.email,u.display_name,s.csrf_token FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=%s AND s.expires_at>now()",
                (token_hash(token),),
            ).fetchone()
        return value

    def identity(self, principal):
        with self.database.transaction(user_id=principal["id"]) as db:
            workspaces = db.execute(
                "SELECT w.id,w.name,m.role FROM workspaces w JOIN memberships m ON m.workspace_id=w.id WHERE m.user_id=%s ORDER BY w.created_at",
                (principal["id"],),
            ).fetchall()
        return {
            "user": {key: principal[key] for key in ["id", "email", "display_name"]},
            "csrf_token": principal["csrf_token"],
            "workspaces": workspaces,
        }

    def role(self, principal, workspace_id):
        with self.database.transaction(workspace_id, principal["id"]) as db:
            row = db.execute(
                "SELECT role FROM memberships WHERE workspace_id=%s AND user_id=%s",
                (workspace_id, principal["id"]),
            ).fetchone()
        return row["role"] if row else None

    def logout(self, token):
        with self.database.transaction() as db:
            db.execute("DELETE FROM sessions WHERE token_hash=%s", (token_hash(token),))

    def integration_route(self, integration_id):
        with self.database.transaction() as db:
            row = db.execute(
                "SELECT workspace_id FROM hook_registry WHERE id=%s", (integration_id,)
            ).fetchone()
        return row["workspace_id"] if row else None

    def ingest(self, workspace_id, integration_id, event):
        payload = event.model_dump()
        digest = payload_digest(payload)
        with self.database.transaction(workspace_id) as db:
            # Serialize only this workspace's same external event key.
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (str(workspace_id) + ":" + event.event_id,),
            )
            integration = db.execute(
                "SELECT * FROM integrations WHERE id=%s FOR SHARE", (integration_id,)
            ).fetchone()
            if not integration or not integration["active"]:
                raise DomainError("The integration is unavailable.", 404)
            existing = db.execute(
                "SELECT id,status,payload_hash FROM orders WHERE workspace_id=%s AND external_id=%s",
                (workspace_id, event.event_id),
            ).fetchone()
            if existing:
                if existing["payload_hash"] != digest:
                    raise DomainError(
                        "This event identifier was already used for different data."
                    )
                return {
                    "id": existing["id"],
                    "status": existing["status"],
                    "duplicate": True,
                }
            order_id = new_id()
            state = (
                "pending_approval"
                if event.amount_cents > integration["approval_threshold"]
                else "queued"
            )
            db.execute(
                "INSERT INTO orders(id,workspace_id,integration_id,external_id,order_number,customer,amount_cents,currency,payload_hash,status,scenario) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    order_id,
                    workspace_id,
                    integration_id,
                    event.event_id,
                    event.order_number,
                    event.customer,
                    event.amount_cents,
                    event.currency,
                    digest,
                    state,
                    event.scenario,
                ),
            )
            if state == "queued":
                self._enqueue(db, workspace_id, order_id)
            audit(
                db,
                workspace_id,
                "order.received",
                order_id,
                detail={
                    "number": event.order_number,
                    "status": state,
                    "synthetic_receiver_scenario": event.scenario,
                },
            )
            return {"id": order_id, "status": state, "duplicate": False}

    @staticmethod
    def _enqueue(db, workspace_id, order_id):
        db.execute(
            "INSERT INTO deliveries(id,workspace_id,order_id,state) VALUES(%s,%s,%s,'queued')",
            (new_id(), workspace_id, order_id),
        )

    def decide(self, workspace_id, order_id, actor_id, decision, note):
        with self.database.transaction(workspace_id, actor_id) as db:
            order = db.execute(
                "SELECT * FROM orders WHERE id=%s FOR UPDATE", (order_id,)
            ).fetchone()
            if not order:
                raise DomainError("Order not found.", 404)
            if order["status"] != "pending_approval":
                raise DomainError("This order has already left the approval queue.")
            db.execute(
                "INSERT INTO approvals(id,workspace_id,order_id,actor_id,decision,note) VALUES(%s,%s,%s,%s,%s,%s)",
                (new_id(), workspace_id, order_id, actor_id, decision, note),
            )
            state = "queued" if decision == "approved" else "rejected"
            db.execute(
                "UPDATE orders SET status=%s,updated_at=now() WHERE id=%s",
                (state, order_id),
            )
            if decision == "approved":
                self._enqueue(db, workspace_id, order_id)
            audit(
                db,
                workspace_id,
                "order." + decision,
                order_id,
                actor_id,
                {"note": note},
            )
        return {"id": order_id, "status": state}

    def retry(self, workspace_id, delivery_id, actor_id):
        with self.database.transaction(workspace_id, actor_id) as db:
            row = db.execute(
                "SELECT * FROM deliveries WHERE id=%s FOR UPDATE", (delivery_id,)
            ).fetchone()
            if not row:
                raise DomainError("Delivery not found.", 404)
            if row["state"] != "dead_letter":
                raise DomainError("Only a dead-letter delivery can be replayed.")
            db.execute(
                "UPDATE deliveries SET state='queued',attempts=0,generation=generation+1,next_attempt_at=now(),lease_until=NULL,claim_token=NULL,last_error=NULL,updated_at=now() WHERE id=%s",
                (delivery_id,),
            )
            db.execute(
                "UPDATE orders SET status='queued',updated_at=now() WHERE id=%s",
                (row["order_id"],),
            )
            audit(db, workspace_id, "delivery.replayed", delivery_id, actor_id)
        return {"id": delivery_id, "status": "queued"}

    def list_orders(self, workspace_id):
        with self.database.transaction(workspace_id) as db:
            return db.execute(
                "SELECT o.*,d.id AS delivery_id,d.state AS delivery_state,d.attempts,d.last_error FROM orders o LEFT JOIN deliveries d ON d.order_id=o.id ORDER BY o.created_at DESC LIMIT 100"
            ).fetchall()

    def order(self, workspace_id, order_id):
        with self.database.transaction(workspace_id) as db:
            row = db.execute("SELECT * FROM orders WHERE id=%s", (order_id,)).fetchone()
            if not row:
                raise DomainError("Order not found.", 404)
            row["approval"] = db.execute(
                "SELECT a.decision,a.note,a.created_at,u.display_name AS reviewer FROM approvals a JOIN users u ON u.id=a.actor_id WHERE a.order_id=%s",
                (order_id,),
            ).fetchone()
            row["delivery"] = db.execute(
                "SELECT * FROM deliveries WHERE order_id=%s", (order_id,)
            ).fetchone()
            if row["delivery"]:
                row["attempts"] = db.execute(
                    "SELECT generation,attempt,http_status,outcome,duration_ms,created_at FROM delivery_attempts WHERE delivery_id=%s ORDER BY created_at",
                    (row["delivery"]["id"],),
                ).fetchall()
            else:
                row["attempts"] = []
            row["timeline"] = db.execute(
                "SELECT a.action,a.detail,a.created_at,u.display_name AS actor FROM audit_events a LEFT JOIN users u ON u.id=a.actor_id WHERE a.entity_id=%s OR a.entity_id=%s ORDER BY a.created_at",
                (order_id, row["delivery"]["id"] if row["delivery"] else None),
            ).fetchall()
        return row

    def overview(self, workspace_id):
        with self.database.transaction(workspace_id) as db:
            counts = db.execute(
                "SELECT count(*) AS total_orders,count(*) FILTER(WHERE status='pending_approval') AS pending_approvals,count(*) FILTER(WHERE status='delivered') AS delivered,count(*) FILTER(WHERE status='dead_letter') AS dead_letters,COALESCE(sum(amount_cents),0) AS observed_order_value FROM orders"
            ).fetchone()
            counts["attempts"] = db.execute(
                "SELECT count(*) AS total,count(*) FILTER(WHERE outcome='delivered') AS accepted FROM delivery_attempts"
            ).fetchone()
            counts["daily"] = db.execute(
                "SELECT created_at::date AS day,count(*) AS received,count(*) FILTER(WHERE status='delivered') AS delivered FROM orders GROUP BY created_at::date ORDER BY day DESC LIMIT 7"
            ).fetchall()
            counts["recent_audit"] = db.execute(
                "SELECT a.action,a.detail,a.created_at,u.display_name AS actor FROM audit_events a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.created_at DESC LIMIT 7"
            ).fetchall()
            return counts

    def integrations(self, workspace_id):
        with self.database.transaction(workspace_id) as db:
            return db.execute(
                "SELECT id,name,active,approval_threshold,created_at FROM integrations ORDER BY created_at"
            ).fetchall()

    def integration_secret(self, workspace_id, integration_id, direction):
        with self.database.transaction(workspace_id) as db:
            row = db.execute(
                "SELECT inbound_cipher,outbound_cipher FROM integrations WHERE id=%s",
                (integration_id,),
            ).fetchone()
        if not row:
            raise DomainError("Integration not found.", 404)
        return self.vault.open(
            row[direction + "_cipher"], str(integration_id) + ":" + direction
        )

    def configure(self, workspace_id, integration_id, actor_id, active, threshold):
        with self.database.transaction(workspace_id, actor_id) as db:
            row = db.execute(
                "UPDATE integrations SET active=%s,approval_threshold=%s WHERE id=%s RETURNING id",
                (active, threshold, integration_id),
            ).fetchone()
            if not row:
                raise DomainError("Integration not found.", 404)
            audit(
                db,
                workspace_id,
                "integration.updated",
                integration_id,
                actor_id,
                {"active": active, "approval_threshold": threshold},
            )

    def team(self, workspace_id):
        with self.database.transaction(workspace_id) as db:
            return db.execute(
                "SELECT u.id,u.display_name,u.email,m.role,m.created_at FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.workspace_id=%s ORDER BY m.created_at",
                (workspace_id,),
            ).fetchall()

    def add_member(self, workspace_id, actor_id, name, email, password, role):
        hashed, user_id = password_hash(password), new_id()
        with self.database.transaction(workspace_id, actor_id) as db:
            if db.execute("SELECT 1 FROM users WHERE email=%s", (email,)).fetchone():
                raise DomainError(
                    "This email cannot be provisioned as a new local account."
                )
            db.execute(
                "INSERT INTO users(id,email,display_name,password_hash) VALUES(%s,%s,%s,%s)",
                (user_id, email, name, hashed),
            )
            db.execute(
                "INSERT INTO memberships(workspace_id,user_id,role) VALUES(%s,%s,%s)",
                (workspace_id, user_id, role),
            )
            audit(db, workspace_id, "member.created", user_id, actor_id, {"role": role})
        return user_id

    def change_role(self, workspace_id, actor_id, target_id, role):
        with self.database.transaction(workspace_id, actor_id) as db:
            # All membership changes share the workspace lock, preventing last-owner races.
            db.execute(
                "SELECT id FROM workspaces WHERE id=%s FOR UPDATE", (workspace_id,)
            )
            row = db.execute(
                "SELECT role FROM memberships WHERE workspace_id=%s AND user_id=%s",
                (workspace_id, target_id),
            ).fetchone()
            if not row:
                raise DomainError("Member not found.", 404)
            owners = db.execute(
                "SELECT count(*) AS count FROM memberships WHERE workspace_id=%s AND role='owner'",
                (workspace_id,),
            ).fetchone()["count"]
            if row["role"] == "owner" and role != "owner" and owners <= 1:
                raise DomainError("A workspace must retain at least one owner.")
            db.execute(
                "UPDATE memberships SET role=%s WHERE workspace_id=%s AND user_id=%s",
                (role, workspace_id, target_id),
            )
            audit(
                db,
                workspace_id,
                "member.role_changed",
                target_id,
                actor_id,
                {"from": row["role"], "to": role},
            )

    def audit_log(self, workspace_id):
        with self.database.transaction(workspace_id) as db:
            return db.execute(
                "SELECT a.id,a.action,a.entity_id,a.detail,a.created_at,u.display_name AS actor FROM audit_events a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.created_at DESC LIMIT 200"
            ).fetchall()

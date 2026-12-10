from concurrent.futures import ThreadPoolExecutor
import secrets
import time
import pytest
import psycopg
from fastapi.testclient import TestClient
from opsrelay.app import create_app
from opsrelay.domain import OrderEvent, DomainError, canonical
from opsrelay.security import (
    Vault,
    password_hash,
    password_matches,
    signature,
    verify_signature,
)
from opsrelay.worker import DeliveryWorker
from opsrelay.receiver import create_receiver


def event(**overrides):
    return OrderEvent(
        event_id="test_" + secrets.token_hex(6),
        order_number="NS-TEST",
        customer="Synthetic Customer",
        amount_cents=48000,
        **overrides,
    )


def ingest(t, **overrides):
    return t["store"].ingest(t["workspace"], t["integration"], event(**overrides))


@pytest.mark.parametrize(
    "change", ["body", "signature", "expired", "future", "huge", "unicode"]
)
def test_signature_rejects_modified_or_stale_requests(change):
    secret, body, stamp = secrets.token_urlsafe(32), b'{"sample":true}', "1800000000"
    supplied = signature(secret, stamp, body)
    assert verify_signature(secret, stamp, body, supplied, clock=1800000000)
    if change == "body":
        body += b" "
    if change == "signature":
        supplied = "0" * 64
    if change == "expired":
        stamp = "1799999000"
    if change == "future":
        stamp = "1800001000"
    if change == "huge":
        stamp = "9" * 5000
    if change == "unicode":
        supplied = "ж" * 64
    assert not verify_signature(secret, stamp, body, supplied, clock=1800000000)


def test_vault_binds_ciphertext_to_purpose_and_uses_private_random_key(tmp_path):
    vault = Vault(tmp_path)
    value = secrets.token_urlsafe(32)
    one, two = vault.seal(value, "one"), vault.seal(value, "one")
    assert one != two and value not in one and vault.open(one, "one") == value
    with pytest.raises(Exception):
        vault.open(one, "other")
    assert (tmp_path / "master.key").stat().st_mode & 0o777 == 0o600


def test_passwords_are_hashed_and_preserve_spaces():
    password = "  " + secrets.token_urlsafe(18) + "  "
    hashed = password_hash(password)
    assert hashed.startswith("$argon2id$") and password not in hashed
    assert password_matches(hashed, password) and not password_matches(
        hashed, password.strip()
    )


def test_actual_postgres_role_and_row_isolation(tenants):
    t = tenants
    row = ingest(t)
    version = t["database"].version()
    assert not version["bypasses_rls"]
    with t["database"].transaction(t["other_workspace"]) as db:
        assert not db.execute(
            "SELECT id FROM orders WHERE id=%s", (row["id"],)
        ).fetchone()
        assert not db.execute(
            "SELECT id FROM integrations WHERE id=%s", (t["integration"],)
        ).fetchone()
    with t["database"].transaction() as db:
        assert db.execute("SELECT count(*) AS n FROM orders").fetchone()["n"] == 0
        assert db.execute("SELECT count(*) AS n FROM workspaces").fetchone()["n"] == 0


def test_cross_workspace_foreign_key_is_rejected_by_database(tenants):
    t = tenants
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with t["database"].transaction(t["workspace"]) as db:
            db.execute(
                "INSERT INTO orders(id,workspace_id,integration_id,external_id,order_number,customer,amount_cents,currency,payload_hash,status) VALUES(gen_random_uuid(),%s,%s,'cross_tenant','NS-CROSS','Synthetic',1,'USD','none','queued')",
                (t["workspace"], t["other_integration"]),
            )


def test_unsigned_expired_and_malformed_webhooks_create_no_order(tenants):
    t, body = tenants, canonical(event().model_dump())
    client = t["client"](t["owner"])
    path = "/hooks/" + str(t["integration"])
    assert client.post(path, content=body).status_code == 401
    secret = t["store"].integration_secret(t["workspace"], t["integration"], "inbound")
    old = str(int(time.time()) - 600)
    assert (
        client.post(
            path,
            content=body,
            headers={
                "X-OpsRelay-Timestamp": old,
                "X-OpsRelay-Signature": signature(secret, old, body),
            },
        ).status_code
        == 401
    )
    malformed, now = b'{"wrong":"schema"}', str(int(time.time()))
    assert (
        client.post(
            path,
            content=malformed,
            headers={
                "X-OpsRelay-Timestamp": now,
                "X-OpsRelay-Signature": signature(secret, now, malformed),
            },
        ).status_code
        == 422
    )
    assert t["store"].list_orders(t["workspace"]) == []


def test_signed_webhook_duplicates_and_payload_conflicts(tenants):
    t = tenants
    value = event()
    client = t["client"](t["owner"])
    secret = t["store"].integration_secret(t["workspace"], t["integration"], "inbound")

    def send(payload):
        body, stamp = canonical(payload), str(int(time.time()))
        return client.post(
            "/hooks/" + str(t["integration"]),
            content=body,
            headers={
                "X-OpsRelay-Timestamp": stamp,
                "X-OpsRelay-Signature": signature(secret, stamp, body),
            },
        )

    first, duplicate = send(value.model_dump()), send(value.model_dump())
    assert (
        first.status_code == 202
        and duplicate.json()["duplicate"]
        and first.json()["id"] == duplicate.json()["id"]
    )
    assert send(value.model_dump() | {"customer": "Changed body"}).status_code == 409
    assert len(t["store"].list_orders(t["workspace"])) == 1


def test_concurrent_ingress_creates_exactly_one_order_and_outbox_row(tenants):
    t, value = tenants, event()
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(
            pool.map(
                lambda _: t["store"].ingest(t["workspace"], t["integration"], value),
                range(8),
            )
        )
    assert (
        len({str(row["id"]) for row in rows}) == 1
        and sum(not row["duplicate"] for row in rows) == 1
    )
    with t["database"].transaction(t["workspace"]) as db:
        assert db.execute("SELECT count(*) AS n FROM deliveries").fetchone()["n"] == 1


@pytest.mark.parametrize("decision", ["approved", "rejected"])
def test_atomic_approval_and_rejection(tenants, decision):
    t = tenants
    value = event()
    value.amount_cents = 240000
    order = t["store"].ingest(t["workspace"], t["integration"], value)
    assert order["status"] == "pending_approval"
    with t["database"].transaction(t["workspace"]) as db:
        assert db.execute("SELECT count(*) AS n FROM deliveries").fetchone()["n"] == 0
    result = t["store"].decide(
        t["workspace"],
        order["id"],
        t["operator"],
        decision,
        "Synthetic review decision",
    )
    assert result["status"] == ("queued" if decision == "approved" else "rejected")
    with pytest.raises(DomainError):
        t["store"].decide(
            t["workspace"], order["id"], t["operator"], decision, "Repeated decision"
        )
    with t["database"].transaction(t["workspace"]) as db:
        assert db.execute("SELECT count(*) AS n FROM deliveries").fetchone()["n"] == (
            1 if decision == "approved" else 0
        )


def test_concurrent_decisions_cannot_create_two_deliveries(tenants):
    t = tenants
    value = event()
    value.amount_cents = 240000
    order = t["store"].ingest(t["workspace"], t["integration"], value)

    def approve(_):
        try:
            t["store"].decide(
                t["workspace"],
                order["id"],
                t["operator"],
                "approved",
                "Concurrent synthetic review",
            )
            return True
        except DomainError:
            return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(approve, range(6)))
    assert sum(outcomes) == 1
    with t["database"].transaction(t["workspace"]) as db:
        assert db.execute("SELECT count(*) AS n FROM approvals").fetchone()["n"] == 1
        assert db.execute("SELECT count(*) AS n FROM deliveries").fetchone()["n"] == 1


def test_api_enforces_role_permissions_workspace_and_csrf(tenants):
    t = tenants
    owner, operator, viewer, other = [
        t["client"](t[key]) for key in ["owner", "operator", "viewer", "other"]
    ]
    row = ingest(t)
    assert other.get("/api/orders/" + str(row["id"])).status_code == 404
    assert (
        other.get(
            "/api/orders", headers={"X-Workspace-ID": str(t["workspace"])}
        ).status_code
        == 403
    )
    assert viewer.post("/api/demo/events").status_code == 403
    assert (
        operator.patch(
            "/api/integrations/" + str(t["integration"]),
            json={"active": False, "approval_threshold": 0},
        ).status_code
        == 403
    )
    assert (
        viewer.post(
            "/api/integrations/" + str(t["integration"]) + "/reveal-inbound"
        ).status_code
        == 403
    )
    assert (
        owner.post("/api/demo/events", headers={"X-CSRF-Token": "wrong"}).status_code
        == 403
    )
    assert (
        owner.post(
            "/api/demo/events", headers={"Origin": "https://outside.test"}
        ).status_code
        == 403
    )
    assert str(row["id"]) not in other.get("/api/export").text


def test_last_owner_and_live_role_changes_are_enforced(tenants):
    t, owner, viewer = (
        tenants,
        tenants["client"](tenants["owner"]),
        tenants["client"](tenants["viewer"]),
    )
    assert (
        owner.patch(
            "/api/team/" + str(t["owner"]), json={"role": "operator"}
        ).status_code
        == 409
    )
    assert (
        owner.patch(
            "/api/team/" + str(t["viewer"]), json={"role": "operator"}
        ).status_code
        == 200
    )
    # Existing sessions pick up current membership roles, without re-login.
    assert viewer.get("/api/session").json()["workspaces"][0]["role"] == "operator"


def test_application_role_cannot_update_or_delete_audit_records(tenants):
    t = tenants
    for command in [
        "UPDATE audit_events SET action='changed'",
        "DELETE FROM audit_events",
    ]:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with t["database"].transaction(t["workspace"]) as db:
                db.execute(command)


def test_competing_workers_only_claim_an_outbox_row_once(tenants):
    t = tenants
    ingest(t)
    workers = [DeliveryWorker(t["settings"], t["store"]) for _ in range(6)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(lambda worker: worker.claim(t["workspace"]), workers))
    claimed = [row for row in rows if row]
    assert len(claimed) == 1 and claimed[0]["attempts"] == 1


def test_receiver_verifies_signature_and_deduplicates_effect(tenants):
    t = tenants
    client = TestClient(create_receiver(t["settings"]), base_url=t["settings"].origin)
    row = ingest(t)
    with t["database"].transaction(t["workspace"]) as db:
        delivery = db.execute(
            "SELECT id FROM deliveries WHERE order_id=%s", (row["id"],)
        ).fetchone()["id"]
    body = canonical(
        {
            "delivery_id": str(delivery),
            "workspace_id": str(t["workspace"]),
            "scenario": "success",
        }
    )
    secret = t["store"].integration_secret(t["workspace"], t["integration"], "outbound")
    stamp = str(int(time.time()))
    headers = {
        "X-Integration-ID": str(t["integration"]),
        "X-Delivery-ID": str(delivery),
        "Idempotency-Key": str(delivery),
        "X-OpsRelay-Timestamp": stamp,
        "X-OpsRelay-Signature": signature(secret, stamp, body),
    }
    assert client.post("/deliveries", content=body).status_code == 401
    first, second = (
        client.post("/deliveries", content=body, headers=headers),
        client.post("/deliveries", content=body, headers=headers),
    )
    assert (
        first.status_code == 200
        and second.json()["duplicate"]
        and first.json()["receipt"] == second.json()["receipt"]
    )


def test_session_cookie_logout_and_login_rate_limit(tenants):
    t = tenants
    owner = t["client"](t["owner"])
    assert owner.get("/api/session").status_code == 200
    assert owner.post("/api/auth/logout").status_code == 200
    assert owner.get("/api/session").status_code == 401
    login = TestClient(
        create_app(t["settings"]),
        base_url=t["settings"].origin,
        headers={"Origin": t["settings"].origin},
    )
    address = "missing-" + secrets.token_hex(5) + "@example.test"
    for _ in range(6):
        assert (
            login.post(
                "/api/auth/login",
                json={"email": address, "password": "incorrect synthetic input"},
            ).status_code
            == 401
        )
    assert (
        login.post(
            "/api/auth/login",
            json={"email": address, "password": "incorrect synthetic input"},
        ).status_code
        == 429
    )


def test_pause_blocks_new_intake_and_secrets_are_not_in_read_models(tenants):
    t = tenants
    secret = t["store"].integration_secret(t["workspace"], t["integration"], "inbound")
    client = t["client"](t["owner"])
    assert secret not in client.get("/api/integrations").text
    with t["database"].transaction(t["workspace"]) as db:
        cipher = db.execute(
            "SELECT inbound_cipher FROM integrations WHERE id=%s", (t["integration"],)
        ).fetchone()["inbound_cipher"]
        assert secret not in cipher
    assert (
        client.patch(
            "/api/integrations/" + str(t["integration"]),
            json={"active": False, "approval_threshold": 100000},
        ).status_code
        == 200
    )
    with pytest.raises(DomainError):
        ingest(t)


def test_streamed_request_body_limit(tenants):
    client = tenants["client"](tenants["owner"])
    response = client.post(
        "/api/auth/login",
        content=iter([b"x" * 20000] * 4),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_simultaneous_owner_demotions_keep_one_owner(tenants):
    t = tenants
    t["store"].change_role(t["workspace"], t["owner"], t["viewer"], "owner")

    def demote(user):
        try:
            t["store"].change_role(t["workspace"], user, user, "viewer")
            return True
        except DomainError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(demote, [t["owner"], t["viewer"]]))
    assert sum(results) == 1
    with t["database"].transaction(t["workspace"]) as db:
        assert (
            db.execute(
                "SELECT count(*) AS n FROM memberships WHERE role='owner'"
            ).fetchone()["n"]
            == 1
        )


def test_missing_master_key_is_not_silently_replaced(tmp_path):
    with pytest.raises(RuntimeError, match="no replacement"):
        Vault(tmp_path, require_existing=True)
    assert not (tmp_path / "master.key").exists()

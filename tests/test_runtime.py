import json
import os
from pathlib import Path
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import httpx
import pytest
from opsrelay.config import ROOT
from opsrelay.domain import canonical
from opsrelay.security import signature
from testing import isolated_database


@pytest.mark.integration
def test_actual_signed_http_workflow_and_crash_recovery(tmp_path):
    admin_path = os.environ.get("OPSRELAY_TEST_ADMIN_CONFIG")
    if not admin_path:
        pytest.skip("Explicit local test database admin configuration required.")
    ports = []
    for _ in range(2):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            ports.append(sock.getsockname()[1])
    with isolated_database(
        json.loads(Path(admin_path).read_text()),
        tmp_path / "native",
        port=ports[0],
        receiver_port=ports[1],
        worker=True,
    ) as (settings, config):
        base = settings.origin
        logs, processes = [], {}

        def wait(predicate, timeout=30):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    value = predicate()
                    if value:
                        return value
                except (OSError, httpx.HTTPError):
                    pass
                time.sleep(0.05)
            raise AssertionError("Real OpsRelay runtime condition timed out.")

        def start(command):
            log = (tmp_path / (command + "-" + str(time.time_ns()) + ".log")).open("w")
            logs.append(log)
            process = subprocess.Popen(
                [sys.executable, "-m", "opsrelay", command, "--config", str(config)],
                cwd=ROOT,
                stdout=log,
                stderr=log,
            )
            processes[command] = process
            address = (
                base + "/api/health"
                if command == "serve"
                else f"http://127.0.0.1:{settings.receiver_port}/health"
            )
            wait(
                lambda: (
                    httpx.get(address, trust_env=False, timeout=2).status_code == 200
                ),
                timeout=15,
            )

        def client():
            return httpx.Client(
                base_url=base, headers={"Origin": base}, trust_env=False, timeout=10
            )

        def register(value, name):
            password = secrets.token_urlsafe(24)
            result = value.post(
                "/api/auth/register",
                json={
                    "name": name,
                    "workspace_name": name + " Demo",
                    "email": secrets.token_hex(6) + "@example.test",
                    "password": password,
                },
            )
            assert result.status_code == 201
            identity = result.json()
            value.headers.update(
                {
                    "X-CSRF-Token": identity["csrf_token"],
                    "X-Workspace-ID": identity["workspaces"][0]["id"],
                }
            )
            return identity

        def get_order(value, identifier):
            response = value.get("/api/orders/" + identifier)
            assert response.status_code == 200
            return response.json()

        def terminal(value, identifier, status):
            return wait(
                lambda: (lambda row: row if row["status"] == status else None)(
                    get_order(value, identifier)
                )
            )

        owner = other = viewer = None
        try:
            start("receiver")
            start("serve")
            owner, other, viewer = client(), client(), client()
            register(owner, "Taylor Quinn")
            assert (
                owner.get("/api/health").json()["application_role_bypasses_rls"]
                is False
            )
            register(other, "Rowan Park")
            assert owner.post("/api/demo/events").status_code == 200
            orders = owner.get("/api/orders").json()["orders"]
            assert len(orders) == 7
            by_number = {row["order_number"]: row for row in orders}
            transient = terminal(owner, by_number["NS-1042"]["id"], "delivered")
            failed = terminal(owner, by_number["NS-1043"]["id"], "dead_letter")
            assert [row["http_status"] for row in transient["attempts"]] == [
                503,
                503,
                200,
            ]
            assert len(failed["attempts"]) == 3
            assert owner.post("/api/demo/events").status_code == 200
            assert len(owner.get("/api/orders").json()["orders"]) == 7
            assert (
                other.get("/api/orders/" + by_number["NS-1044"]["id"]).status_code
                == 404
            )
            assert other.get("/api/orders").json()["orders"] == []
            password, email = (
                secrets.token_urlsafe(24),
                secrets.token_hex(6) + "@example.test",
            )
            assert (
                owner.post(
                    "/api/team",
                    json={
                        "name": "Casey Lane",
                        "email": email,
                        "password": password,
                        "role": "viewer",
                    },
                ).status_code
                == 201
            )
            user = viewer.post(
                "/api/auth/login", json={"email": email, "password": password}
            ).json()
            viewer.headers.update(
                {
                    "X-CSRF-Token": user["csrf_token"],
                    "X-Workspace-ID": user["workspaces"][0]["id"],
                }
            )
            assert (
                viewer.post(
                    "/api/orders/" + by_number["NS-1044"]["id"] + "/decision",
                    json={"decision": "approved", "note": "Attempted viewer decision"},
                ).status_code
                == 403
            )
            assert (
                owner.post(
                    "/api/orders/" + by_number["NS-1044"]["id"] + "/decision",
                    json={
                        "decision": "approved",
                        "note": "Native synthetic purchase reviewed",
                    },
                ).status_code
                == 200
            )
            approved = terminal(owner, by_number["NS-1044"]["id"], "delivered")
            assert approved["approval"]["reviewer"] == "Taylor Quinn"
            assert (
                owner.post(
                    "/api/orders/" + by_number["NS-1047"]["id"] + "/decision",
                    json={
                        "decision": "rejected",
                        "note": "Native synthetic purchase declined",
                    },
                ).status_code
                == 200
            )
            assert get_order(owner, by_number["NS-1047"]["id"])["delivery"] is None
            delivery = failed["delivery"]["id"]
            assert (
                owner.post(
                    "/api/deliveries/" + delivery + "/recover-reference"
                ).status_code
                == 200
            )
            assert (
                owner.post("/api/deliveries/" + delivery + "/replay").status_code == 200
            )
            replay = terminal(owner, failed["id"], "delivered")
            assert (
                replay["delivery"]["id"] == delivery
                and replay["delivery"]["generation"] == 2
            )
            assert [row["http_status"] for row in replay["attempts"]] == [
                503,
                503,
                503,
                200,
            ]
            integration = owner.get("/api/integrations").json()["integrations"][0]["id"]
            secret = owner.post(
                "/api/integrations/" + integration + "/reveal-inbound"
            ).json()["secret"]
            payload = canonical(
                {
                    "event_id": "native_crash_" + secrets.token_hex(6),
                    "order_number": "NS-CRASH",
                    "customer": "Synthetic delayed confirmation",
                    "amount_cents": 45000,
                    "currency": "USD",
                    "scenario": "timeout_once",
                }
            )
            timestamp = str(int(time.time()))
            signed = owner.post(
                "/hooks/" + integration,
                content=payload,
                headers={
                    "Content-Type": "application/json",
                    "X-OpsRelay-Timestamp": timestamp,
                    "X-OpsRelay-Signature": signature(secret, timestamp, payload),
                },
            )
            assert signed.status_code == 202
            crash_id = signed.json()["id"]
            claim = wait(
                lambda: (
                    lambda row: (
                        row
                        if row["delivery"] and row["delivery"]["state"] == "sending"
                        else None
                    )
                )(get_order(owner, crash_id))
            )
            crash_delivery = claim["delivery"]["id"]

            def accepted_receipt():
                with sqlite3.connect(
                    settings.data_dir / "receiver/receipts.sqlite3"
                ) as db:
                    row = db.execute(
                        "SELECT receipt FROM receipts WHERE id=? AND accepted=1",
                        (crash_delivery,),
                    ).fetchone()
                    return row[0] if row else None

            accepted = wait(accepted_receipt, timeout=2)
            processes["serve"].kill()
            processes["serve"].wait(timeout=5)
            start("serve")
            recovered = terminal(owner, crash_id, "delivered")
            assert recovered["delivery"]["receipt"] == accepted
            assert recovered["delivery"]["attempts"] == 2
            assert [row["outcome"] for row in recovered["attempts"]] == [
                "lease_expired",
                "delivered",
            ]
            assert (
                get_order(owner, approved["id"])["approval"]["note"]
                == "Native synthetic purchase reviewed"
            )
            assert any(
                event["action"] == "order.approved"
                for event in get_order(owner, approved["id"])["timeline"]
            )
            assert owner.get("/api/session").status_code == 200
            receipt = {
                "database": "PostgreSQL",
                "application_role_bypasses_rls": False,
                "signedInboundHttp": True,
                "eventDeduplication": True,
                "approvalCreatesActualDelivery": True,
                "rejectionHasNoDelivery": True,
                "viewerMutationDenied": True,
                "otherCompanyCannotReadOrders": True,
                "transientHttpStatuses": [503, 503, 200],
                "deadLetterAndReplayStatuses": [503, 503, 503, 200],
                "replayPreservesDeliveryIdentifier": True,
                "crashAfterReceiverAcceptedBeforeSenderRecorded": True,
                "expiredLeaseRecovered": True,
                "receiverEffectDeduplicated": True,
                "sessionAndAuditSurviveProcessCrash": True,
                "crashRecoveryAttempts": ["lease_expired", "delivered"],
            }
            path = os.environ.get("OPSRELAY_VERIFICATION_RECEIPT")
            if path:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text(json.dumps(receipt, indent=2) + "\n")
        finally:
            for value in [owner, other, viewer]:
                if value:
                    value.close()
            for process in reversed(list(processes.values())):
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            for log in logs:
                log.close()

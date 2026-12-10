"""A real HTTP reference target with its own durable idempotency receipts.

Synthetic fault scenarios are explicit; this is not a Shopify/Stripe integration.
"""

from contextlib import contextmanager
import asyncio
import hashlib
import json
import secrets
import sqlite3
import uuid
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from .db import Database
from .domain import DomainError
from .security import Vault, verify_signature
from .store import Store


def create_receiver(settings):
    directory = settings.data_dir / "receiver"
    directory.mkdir(exist_ok=True, mode=0o700)
    database = directory / "receipts.sqlite3"

    @contextmanager
    def connect():
        connection = sqlite3.connect(database, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    with connect() as db:
        db.executescript(
            "PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,workspace TEXT NOT NULL,payload_hash TEXT NOT NULL,attempts INTEGER NOT NULL,receipt TEXT,accepted INTEGER NOT NULL DEFAULT 0); CREATE TABLE IF NOT EXISTS recovered(id TEXT PRIMARY KEY);"
        )
    database.chmod(0o600)
    application_db = Database(settings.database)
    store = Store(
        application_db,
        Vault(settings.data_dir, require_existing=application_db.has_integrations()),
    )
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    from .app import BodyLimit
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    app.add_middleware(BodyLimit)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    async def authenticated(request):
        body = await request.body()
        if len(body) > 65536:
            return (
                None,
                None,
                JSONResponse(
                    {"detail": "Request exceeds the reference receiver limit."},
                    status_code=413,
                ),
            )
        integration = request.headers.get("x-integration-id", "")
        try:
            uuid.UUID(integration)
            workspace = store.integration_route(integration)
            if not workspace:
                raise ValueError
            secret = store.integration_secret(workspace, integration, "outbound")
        except (ValueError, DomainError):
            return (
                None,
                None,
                JSONResponse(
                    {"detail": "Signature verification failed."}, status_code=401
                ),
            )
        if not verify_signature(
            secret,
            request.headers.get("x-opsrelay-timestamp", ""),
            body,
            request.headers.get("x-opsrelay-signature", ""),
        ):
            return (
                None,
                None,
                JSONResponse(
                    {"detail": "Signature verification failed."}, status_code=401
                ),
            )
        try:
            value = json.loads(body)
        except (ValueError, UnicodeError):
            return (
                None,
                None,
                JSONResponse({"detail": "Invalid JSON."}, status_code=422),
            )
        return body, (workspace, value), None

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "type": "local-reference-receiver",
            "not_a_payment_processor": True,
        }

    @app.post("/deliveries")
    async def deliver(request: Request):
        body, parsed, failure = await authenticated(request)
        if failure:
            return failure
        workspace, value = parsed
        delivery = value.get("delivery_id", "")
        try:
            uuid.UUID(delivery)
        except (ValueError, TypeError):
            return JSONResponse(
                {"detail": "Invalid delivery identifier."}, status_code=422
            )
        if (
            value.get("workspace_id") != str(workspace)
            or request.headers.get("idempotency-key") != delivery
            or request.headers.get("x-delivery-id") != delivery
        ):
            return JSONResponse(
                {"detail": "Delivery identity mismatch."}, status_code=422
            )
        digest = hashlib.sha256(body).hexdigest()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM receipts WHERE id=?", (delivery,)
            ).fetchone()
            if row and row["payload_hash"] != digest:
                return JSONResponse(
                    {"detail": "Idempotency payload conflict."}, status_code=409
                )
            if row and row["accepted"]:
                return {
                    "delivery_id": delivery,
                    "receipt": row["receipt"],
                    "duplicate": True,
                }
            attempt = (row["attempts"] if row else 0) + 1
            db.execute(
                "INSERT INTO receipts(id,workspace,payload_hash,attempts) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET attempts=excluded.attempts",
                (delivery, str(workspace), digest, attempt),
            )
            recovered = db.execute(
                "SELECT 1 FROM recovered WHERE id=?", (delivery,)
            ).fetchone()
            should_fail = not recovered and (
                value.get("scenario") == "permanent"
                or value.get("scenario") == "transient"
                and attempt <= 2
            )
            if should_fail:
                return JSONResponse(
                    {"detail": "Deliberate synthetic receiver fault."}, status_code=503
                )
            receipt = "rcpt_" + secrets.token_hex(12)
            db.execute(
                "UPDATE receipts SET accepted=1,receipt=? WHERE id=?",
                (receipt, delivery),
            )
        if value.get("scenario") == "timeout_once" and attempt == 1:
            # The effect is durably accepted before the delayed HTTP confirmation.
            await asyncio.sleep(3)
        return {"delivery_id": delivery, "receipt": receipt, "duplicate": False}

    @app.post("/controls/recover")
    async def recover(request: Request):
        _, parsed, failure = await authenticated(request)
        if failure:
            return failure
        workspace, value = parsed
        delivery = value.get("delivery_id", "")
        try:
            uuid.UUID(delivery)
        except (ValueError, TypeError):
            return JSONResponse(
                {"detail": "Invalid delivery identifier."}, status_code=422
            )
        with connect() as db:
            row = db.execute(
                "SELECT workspace FROM receipts WHERE id=?", (delivery,)
            ).fetchone()
            if not row or row["workspace"] != str(workspace):
                return JSONResponse(
                    {"detail": "Reference receipt not found."}, status_code=404
                )
            db.execute(
                "INSERT INTO recovered VALUES(?) ON CONFLICT DO NOTHING", (delivery,)
            )
        return {
            "recovered": True,
            "delivery_id": delivery,
            "scope": "local synthetic fault only",
        }

    return app

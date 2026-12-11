from contextlib import asynccontextmanager
import asyncio
import hmac
import json
import time
from typing import Literal
from uuid import UUID
import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from .config import ROOT
from .db import Database
from .domain import DomainError, OrderEvent, canonical
from .security import Vault, signature, verify_signature, token_hash
from .store import Store, audit
from .worker import DeliveryWorker


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)
        data, total = [], 0
        while True:
            try:
                message = await asyncio.wait_for(receive(), timeout=5)
            except TimeoutError:
                return await JSONResponse(
                    {"detail": "Request body timed out."}, status_code=408
                )(scope, receive, send)
            if message["type"] == "http.disconnect":
                return
            part = message.get("body", b"")
            total += len(part)
            if total > 65536:
                return await JSONResponse(
                    {"detail": "Request exceeds 64 KiB."}, status_code=413
                )(scope, receive, send)
            data.append(part)
            if not message.get("more_body", False):
                break
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {
                    "type": "http.request",
                    "body": b"".join(data),
                    "more_body": False,
                }
            return await receive()

        await self.app(scope, replay, send)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Register(StrictModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=70)
    email: str = Field(
        min_length=5,
        max_length=120,
        pattern=r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
    )
    password: str = Field(min_length=12, max_length=128)
    workspace_name: str = Field(min_length=2, max_length=70)


class Login(StrictModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class Decision(StrictModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(min_length=3, max_length=240)


class Configuration(StrictModel):
    active: bool
    approval_threshold: int = Field(strict=True, ge=0, le=100000000)


class Member(StrictModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=70)
    email: str = Field(
        min_length=5,
        max_length=120,
        pattern=r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
    )
    password: str = Field(min_length=12, max_length=128)
    role: Literal["owner", "operator", "viewer"]


class Role(StrictModel):
    role: Literal["owner", "operator", "viewer"]


DEMO_EVENTS = [
    {
        "event_id": "demo_001",
        "order_number": "NS-1041",
        "customer": "Birch Design",
        "amount_cents": 48000,
        "scenario": "success",
    },
    {
        "event_id": "demo_002",
        "order_number": "NS-1042",
        "customer": "Clay Works",
        "amount_cents": 32000,
        "scenario": "transient",
    },
    {
        "event_id": "demo_003",
        "order_number": "NS-1043",
        "customer": "Vale Office",
        "amount_cents": 76000,
        "scenario": "permanent",
    },
    {
        "event_id": "demo_004",
        "order_number": "NS-1044",
        "customer": "Aperture Labs",
        "amount_cents": 245000,
        "scenario": "success",
    },
    {
        "event_id": "demo_005",
        "order_number": "NS-1045",
        "customer": "Ember Studio",
        "amount_cents": 590000,
        "scenario": "success",
    },
    {
        "event_id": "demo_006",
        "order_number": "NS-1046",
        "customer": "Atlas Workshop",
        "amount_cents": 128000,
        "scenario": "success",
    },
    {
        "event_id": "demo_007",
        "order_number": "NS-1047",
        "customer": "Coast Supply",
        "amount_cents": 183000,
        "scenario": "success",
    },
]


def create_app(settings):
    database = Database(settings.database)
    store = Store(
        database, Vault(settings.data_dir, require_existing=database.has_integrations())
    )
    worker = DeliveryWorker(settings, store)

    @asynccontextmanager
    async def lifespan(app):
        version = database.version()
        if version["bypasses_rls"]:
            raise RuntimeError(
                "Dispatch must run with a non-superuser, NOBYPASSRLS application role."
            )
        if settings.worker_enabled:
            worker.start()
        yield
        if settings.worker_enabled:
            worker.stop()

    app = FastAPI(
        title="Dispatch",
        version="1.2.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.store, app.state.settings, app.state.worker = store, settings, worker
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.add_middleware(BodyLimit)

    @app.middleware("http")
    async def boundaries(request: Request, call_next):
        if request.method in {
            "POST",
            "PATCH",
            "PUT",
            "DELETE",
        } and request.url.path.startswith("/api/"):
            if request.headers.get("origin") not in {
                settings.origin,
                settings.origin.replace("127.0.0.1", "localhost"),
            }:
                return JSONResponse(
                    {"detail": "A matching local workspace origin is required."},
                    status_code=403,
                )
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, error):
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error):
        return JSONResponse(
            {
                "detail": "Request validation failed. Check the field formats and limits."
            },
            status_code=422,
        )

    @app.exception_handler(psycopg.IntegrityError)
    async def conflict(request, error):
        return JSONResponse(
            {"detail": "The change conflicts with the current workspace state."},
            status_code=409,
        )

    def principal(request: Request):
        actor = store.principal(request.cookies.get("opsrelay_session"))
        if not actor:
            raise HTTPException(401, "Sign in to this workspace.")
        if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
            supplied = request.headers.get("x-csrf-token", "")
            if not hmac.compare_digest(supplied.encode(), actor["csrf_token"].encode()):
                raise HTTPException(
                    403, "The session verification token is missing or invalid."
                )
        return actor

    def context(request: Request, actor=Depends(principal)):
        try:
            workspace_id = UUID(request.headers.get("x-workspace-id", ""))
        except ValueError:
            raise HTTPException(400, "Choose a workspace.") from None
        role = store.role(actor, workspace_id)
        if not role:
            raise HTTPException(403, "You do not have access to this workspace.")
        return {"workspace_id": workspace_id, "actor": actor, "role": role}

    def require(value, roles):
        if value["role"] not in roles:
            raise HTTPException(403, "Your workspace role does not allow this action.")

    def signed_post(url, integration_id, secret, value):
        body, timestamp = canonical(value), str(int(time.time()))
        with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
            return client.post(
                url,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Integration-ID": str(integration_id),
                    "X-OpsRelay-Timestamp": timestamp,
                    "X-OpsRelay-Signature": signature(secret, timestamp, body),
                },
            )

    def set_session(response, user_id):
        token = store.session(user_id)
        response.set_cookie(
            "opsrelay_session",
            token,
            httponly=True,
            secure=settings.cookie_secure,
            samesite="strict",
            max_age=28800,
            path="/",
        )
        return store.identity(store.principal(token))

    @app.get("/api/health")
    def health():
        version = database.version()
        return {
            "status": "ok",
            "version": "1.2.0",
            "database": "PostgreSQL",
            "application_role_bypasses_rls": version["bypasses_rls"],
            "receiver": "local-reference",
            "mode": "loopback-reference-application",
        }

    @app.post("/api/auth/register", status_code=201)
    def register(body: Register, response: Response):
        user = store.create_workspace(
            body.name, body.email.lower(), body.password, body.workspace_name
        )
        return set_session(response, user)

    @app.post("/api/auth/login")
    def login(body: Login, request: Request, response: Response):
        user = store.login(
            body.email.lower(),
            body.password,
            token_hash(
                (request.client.host if request.client else "local")
                + ":"
                + body.email.lower()
            ),
        )
        return set_session(response, user)

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response, actor=Depends(principal)):
        store.logout(request.cookies.get("opsrelay_session"))
        response.delete_cookie("opsrelay_session", path="/")
        return {"signed_out": True}

    @app.get("/api/session")
    def session(actor=Depends(principal)):
        return store.identity(actor)

    @app.get("/api/overview")
    def overview(value=Depends(context)):
        return store.overview(value["workspace_id"])

    @app.get("/api/orders")
    def orders(value=Depends(context)):
        return {"orders": store.list_orders(value["workspace_id"])}

    @app.get("/api/orders/{order_id}")
    def order(order_id: UUID, value=Depends(context)):
        result = store.order(value["workspace_id"], order_id)
        if result["delivery"]:
            result["delivery"].pop("claim_token", None)
        return result

    @app.post("/api/orders/{order_id}/decision")
    def decide(order_id: UUID, body: Decision, value=Depends(context)):
        require(value, {"owner", "operator"})
        return store.decide(
            value["workspace_id"],
            order_id,
            value["actor"]["id"],
            body.decision,
            body.note,
        )

    @app.post("/api/deliveries/{delivery_id}/replay")
    def replay(delivery_id: UUID, value=Depends(context)):
        require(value, {"owner", "operator"})
        return store.retry(value["workspace_id"], delivery_id, value["actor"]["id"])

    @app.post("/api/deliveries/{delivery_id}/recover-reference")
    def recover(delivery_id: UUID, value=Depends(context)):
        require(value, {"owner", "operator"})
        with database.transaction(value["workspace_id"]) as db:
            row = db.execute(
                "SELECT o.integration_id FROM deliveries d JOIN orders o ON o.id=d.order_id WHERE d.id=%s AND d.state='dead_letter'",
                (delivery_id,),
            ).fetchone()
        if not row:
            raise HTTPException(404, "Dead-letter delivery not found.")
        secret = store.integration_secret(
            value["workspace_id"], row["integration_id"], "outbound"
        )
        try:
            response = signed_post(
                settings.receiver_url.replace("/deliveries", "/controls/recover"),
                row["integration_id"],
                secret,
                {"delivery_id": str(delivery_id)},
            )
            if response.status_code != 200:
                raise ValueError
        except (httpx.HTTPError, ValueError):
            raise HTTPException(
                502, "The reference receiver could not be recovered."
            ) from None
        with database.transaction(value["workspace_id"]) as db:
            audit(
                db,
                value["workspace_id"],
                "demo.receiver_recovered",
                delivery_id,
                value["actor"]["id"],
            )
        return {"recovered": True, "scope": "synthetic local receiver only"}

    @app.get("/api/integrations")
    def integrations(value=Depends(context)):
        return {
            "integrations": store.integrations(value["workspace_id"]),
            "receiver_url": settings.receiver_url,
        }

    @app.patch("/api/integrations/{integration_id}")
    def configure(integration_id: UUID, body: Configuration, value=Depends(context)):
        require(value, {"owner"})
        store.configure(
            value["workspace_id"],
            integration_id,
            value["actor"]["id"],
            body.active,
            body.approval_threshold,
        )
        return {"updated": True}

    @app.post("/api/integrations/{integration_id}/reveal-inbound")
    def reveal(integration_id: UUID, value=Depends(context)):
        require(value, {"owner"})
        secret = store.integration_secret(
            value["workspace_id"], integration_id, "inbound"
        )
        with database.transaction(value["workspace_id"], value["actor"]["id"]) as db:
            audit(
                db,
                value["workspace_id"],
                "integration.secret_revealed",
                integration_id,
                value["actor"]["id"],
            )
        return {
            "secret": secret,
            "scope": "Runtime secret. Do not commit or include in shared captures.",
        }

    @app.get("/api/team")
    def team(value=Depends(context)):
        return {"members": store.team(value["workspace_id"])}

    @app.post("/api/team", status_code=201)
    def provision(body: Member, value=Depends(context)):
        require(value, {"owner"})
        user = store.add_member(
            value["workspace_id"],
            value["actor"]["id"],
            body.name,
            body.email.lower(),
            body.password,
            body.role,
        )
        return {"id": user, "created": True}

    @app.patch("/api/team/{user_id}")
    def role(user_id: UUID, body: Role, value=Depends(context)):
        require(value, {"owner"})
        store.change_role(
            value["workspace_id"], value["actor"]["id"], user_id, body.role
        )
        return {"updated": True}

    @app.get("/api/audit")
    def audit_log(value=Depends(context)):
        return {"events": store.audit_log(value["workspace_id"])}

    @app.get("/api/export")
    def export(value=Depends(context)):
        from fastapi.encoders import jsonable_encoder

        data = {
            "application": "Dispatch 1.2.0",
            "scope": "Current authenticated workspace; synthetic reference-receiver workflow, no payment execution.",
            "orders": store.list_orders(value["workspace_id"]),
            "audit": store.audit_log(value["workspace_id"]),
        }
        return Response(
            json.dumps(jsonable_encoder(data), indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="opsrelay-workspace.json"'
            },
        )

    @app.post("/api/demo/events")
    def demo_events(value=Depends(context)):
        require(value, {"owner", "operator"})
        integration = store.integrations(value["workspace_id"])[0]
        secret = store.integration_secret(
            value["workspace_id"], integration["id"], "inbound"
        )
        outcomes = []
        for fixture in DEMO_EVENTS:
            try:
                response = signed_post(
                    settings.origin + "/hooks/" + str(integration["id"]),
                    integration["id"],
                    secret,
                    OrderEvent(**fixture).model_dump(),
                )
                if response.status_code != 202:
                    raise ValueError
                outcomes.append(response.json())
            except (httpx.HTTPError, ValueError):
                raise HTTPException(
                    502,
                    "The local signed-event submission did not finish. Refresh orders before repeating; event identifiers prevent duplicate orders.",
                ) from None
        return {"orders": outcomes, "synthetic": True}

    @app.post("/hooks/{integration_id}", status_code=202)
    async def webhook(integration_id: UUID, request: Request):
        body = await request.body()
        workspace = await run_in_threadpool(store.integration_route, integration_id)
        if not workspace:
            raise HTTPException(401, "Signature verification failed.")
        secret = await run_in_threadpool(
            store.integration_secret, workspace, integration_id, "inbound"
        )
        if not verify_signature(
            secret,
            request.headers.get("x-opsrelay-timestamp", ""),
            body,
            request.headers.get("x-opsrelay-signature", ""),
        ):
            raise HTTPException(401, "Signature verification failed.")
        try:
            event = OrderEvent.model_validate_json(body)
        except ValueError:
            raise HTTPException(
                422, "The signed event does not match the order schema."
            ) from None
        return await run_in_threadpool(store.ingest, workspace, integration_id, event)

    built = ROOT / "frontend/dist"
    if (built / "assets").exists():
        app.mount("/assets", StaticFiles(directory=built / "assets"), name="assets")

    @app.get("/", response_class=HTMLResponse)
    def home():
        if not (built / "index.html").is_file():
            return HTMLResponse(
                "Build the frontend using the README before opening the workspace.",
                status_code=503,
            )
        return HTMLResponse((built / "index.html").read_text())

    return app

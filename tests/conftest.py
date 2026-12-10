import json
import os
from pathlib import Path
import secrets
import sys
import pytest
from fastapi.testclient import TestClient
from opsrelay.app import create_app
from opsrelay.db import Database
from opsrelay.security import Vault
from opsrelay.store import Store

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from testing import isolated_database


@pytest.fixture(scope="session")
def database_env(tmp_path_factory):
    path = os.environ.get("OPSRELAY_TEST_ADMIN_CONFIG")
    if not path:
        pytest.skip(
            "Database checks require an explicit local OPSRELAY_TEST_ADMIN_CONFIG; see README."
        )
    admin = json.loads(Path(path).read_text())
    with isolated_database(admin, tmp_path_factory.mktemp("opsrelay-db")) as values:
        yield values


@pytest.fixture
def tenants(database_env):
    settings, _ = database_env
    database = Database(settings.database)
    store = Store(database, Vault(settings.data_dir))
    suffix = secrets.token_hex(6)
    passwords = {
        key: secrets.token_urlsafe(20)
        for key in ["owner", "operator", "viewer", "other"]
    }
    owner = store.create_workspace(
        "Morgan Lee",
        "morgan-" + suffix + "@northstar.example.test",
        passwords["owner"],
        "Northstar Supply",
    )
    other = store.create_workspace(
        "Blair Reed",
        "blair-" + suffix + "@seabrook.example.test",
        passwords["other"],
        "Seabrook Operations",
    )
    owner_identity = store.identity(store.principal(store.session(owner)))
    other_identity = store.identity(store.principal(store.session(other)))
    workspace, other_workspace = (
        owner_identity["workspaces"][0]["id"],
        other_identity["workspaces"][0]["id"],
    )
    operator = store.add_member(
        workspace,
        owner,
        "Avery Stone",
        "avery-" + suffix + "@northstar.example.test",
        passwords["operator"],
        "operator",
    )
    viewer = store.add_member(
        workspace,
        owner,
        "Jordan Vale",
        "jordan-" + suffix + "@northstar.example.test",
        passwords["viewer"],
        "viewer",
    )
    app = create_app(settings)

    def client(user):
        value = TestClient(app, base_url=settings.origin)
        token = store.session(user)
        identity = store.identity(store.principal(token))
        value.cookies.set("opsrelay_session", token)
        value.headers.update(
            {
                "Origin": settings.origin,
                "X-CSRF-Token": identity["csrf_token"],
                "X-Workspace-ID": str(identity["workspaces"][0]["id"]),
            }
        )
        return value

    return {
        "settings": settings,
        "database": database,
        "store": store,
        "workspace": workspace,
        "other_workspace": other_workspace,
        "owner": owner,
        "other": other,
        "operator": operator,
        "viewer": viewer,
        "client": client,
        "integration": store.integrations(workspace)[0]["id"],
        "other_integration": store.integrations(other_workspace)[0]["id"],
    }

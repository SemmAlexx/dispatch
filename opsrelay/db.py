from contextlib import contextmanager
import uuid
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from .config import ROOT


def new_id():
    return str(uuid.uuid4())


class Database:
    def __init__(self, parameters):
        self.parameters = parameters

    @contextmanager
    def transaction(self, workspace_id=None, user_id=None):
        with psycopg.connect(
            **self.parameters, row_factory=dict_row, connect_timeout=5
        ) as connection:
            connection.execute("SET LOCAL statement_timeout='5s'")
            connection.execute("SET LOCAL TIME ZONE 'UTC'")
            connection.execute(
                "SELECT set_config('opsrelay.workspace_id',%s,true),set_config('opsrelay.user_id',%s,true)",
                (str(workspace_id or ""), str(user_id or "")),
            )
            yield connection

    def version(self):
        with self.transaction() as connection:
            return connection.execute(
                "SELECT current_user AS role,version() AS version,(SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=current_user) AS bypasses_rls"
            ).fetchone()

    def has_integrations(self):
        with self.transaction() as connection:
            return bool(
                connection.execute("SELECT 1 FROM hook_registry LIMIT 1").fetchone()
            )


def bootstrap(admin_parameters, app_parameters):
    """Run only against a fresh, explicitly configured database owned by the caller."""
    with psycopg.connect(**admin_parameters) as admin:
        role = app_parameters["user"]
        if not admin.execute(
            "SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)
        ).fetchone():
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOINHERIT"
                ).format(sql.Identifier(role), sql.Literal(app_parameters["password"]))
            )
        else:
            raise RuntimeError(
                "The requested application role already exists. Use a fresh demo database/role."
            )
        admin.execute((ROOT / "opsrelay/schema.sql").read_text(), prepare=False)
        admin.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(admin_parameters["dbname"]), sql.Identifier(role)
            )
        )
        admin.execute(
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role))
        )
        admin.execute(
            sql.SQL(
                "GRANT SELECT,INSERT,UPDATE,DELETE ON users,sessions,login_limits,workspace_registry,hook_registry,workspaces,memberships,integrations,orders,approvals,deliveries,delivery_attempts,audit_events TO {}"
            ).format(sql.Identifier(role))
        )
        admin.execute(
            sql.SQL("GRANT SELECT ON schema_version TO {}").format(sql.Identifier(role))
        )
        # Audit history can only be appended by this application's database role.
        admin.execute(
            sql.SQL("REVOKE UPDATE,DELETE ON audit_events FROM {}").format(
                sql.Identifier(role)
            )
        )

"""Isolated test-database lifecycle. Never targets an existing application database."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import secrets
import uuid
import psycopg
from psycopg import sql


@contextmanager
def isolated_database(admin, directory, port=8910, receiver_port=8911, worker=False):
    from opsrelay.config import Settings
    from opsrelay.db import bootstrap

    if (
        admin.get("host") not in {"127.0.0.1", "localhost"}
        or admin.get("dbname") != "postgres"
    ):
        raise RuntimeError(
            "Test setup accepts only an explicitly configured local PostgreSQL admin connection to postgres."
        )
    suffix = uuid.uuid4().hex[:12]
    database_name, role_name = "opsrelay_test_" + suffix, "opsrelay_role_" + suffix
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with psycopg.connect(**admin, autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name))
        )
    owner = admin | {"dbname": database_name}
    app = owner | {"user": role_name, "password": secrets.token_urlsafe(36)}
    try:
        bootstrap(owner, app)
        settings = Settings(
            database=app,
            data_dir=directory,
            port=port,
            receiver_port=receiver_port,
            worker_enabled=worker,
        )
        config = directory / "config.json"
        fd = os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(
                json.dumps(
                    {
                        "database": app,
                        "data_dir": str(directory),
                        "port": port,
                        "receiver_port": receiver_port,
                        "worker_enabled": worker,
                    },
                    indent=2,
                )
            )
        yield settings, config
    finally:
        with psycopg.connect(**admin, autocommit=True) as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(database_name)
                )
            )
            connection.execute(
                sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role_name))
            )

"""Start a private loopback PostgreSQL cluster using an existing PostgreSQL install.

No database binaries are installed by this script; --bin points to the user's tools.
Credentials are generated into ignored private files, never printed.
"""

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def write_private(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(value)


def start(directory, binary, port, app_port, receiver_port):
    import psycopg
    from opsrelay.db import bootstrap

    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    cluster = directory / "postgres"
    admin_secret = directory / "admin-password"
    if not admin_secret.exists():
        write_private(admin_secret, secrets.token_urlsafe(36))
    if not (cluster / "PG_VERSION").exists():
        subprocess.run(
            [
                str(binary / "initdb"),
                "-D",
                str(cluster),
                "-U",
                "opsrelay_admin",
                "--pwfile",
                str(admin_secret),
                "--auth-host=scram-sha-256",
                "--auth-local=scram-sha-256",
                "--encoding=UTF8",
                "--locale=C",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    pg_ctl = str(binary / "pg_ctl")
    if (
        subprocess.run(
            [pg_ctl, "-D", str(cluster), "status"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        != 0
    ):
        subprocess.run(
            [
                pg_ctl,
                "-D",
                str(cluster),
                "-l",
                str(directory / "postgres.log"),
                "-o",
                f"-h 127.0.0.1 -p {port} -k ''",
                "-w",
                "start",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    config = directory / "config.json"
    if config.exists():
        print(
            "Existing private PostgreSQL workspace is running. Configuration was preserved."
        )
        return
    admin = {
        "host": "127.0.0.1",
        "port": port,
        "user": "opsrelay_admin",
        "password": admin_secret.read_text().strip(),
        "dbname": "postgres",
    }
    with psycopg.connect(**admin, autocommit=True) as connection:
        if connection.execute(
            "SELECT 1 FROM pg_database WHERE datname='opsrelay_demo'"
        ).fetchone():
            raise RuntimeError(
                "A database already exists without its configuration. Inspect it manually; no data was reset."
            )
        connection.execute("CREATE DATABASE opsrelay_demo")
    admin["dbname"] = "opsrelay_demo"
    app = admin | {"user": "opsrelay_app", "password": secrets.token_urlsafe(36)}
    bootstrap(admin, app)
    write_private(
        config,
        json.dumps(
            {
                "database": app,
                "data_dir": str(directory),
                "port": app_port,
                "receiver_port": receiver_port,
            },
            indent=2,
        )
        + "\n",
    )
    print(
        "Private PostgreSQL workspace initialized. Application credentials are stored only in the local configuration file."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["start", "stop"])
    parser.add_argument(
        "--bin",
        type=Path,
        default=Path(shutil.which("pg_ctl") or "/missing/pg_ctl").parent,
    )
    parser.add_argument("--data-dir", type=Path, default=ROOT / ".opsrelay")
    parser.add_argument("--port", type=int, default=55439)
    parser.add_argument("--app-port", type=int, default=8796)
    parser.add_argument("--receiver-port", type=int, default=8797)
    args = parser.parse_args()
    if not (args.bin / "pg_ctl").is_file():
        parser.error("Provide --bin pointing to an installed PostgreSQL bin directory.")
    if not all(
        1024 <= value <= 65535
        for value in [args.port, args.app_port, args.receiver_port]
    ):
        parser.error("Ports must be between 1024 and 65535.")
    if args.command == "start":
        start(args.data_dir, args.bin, args.port, args.app_port, args.receiver_port)
    else:
        subprocess.run(
            [
                str(args.bin / "pg_ctl"),
                "-D",
                str(args.data_dir.resolve() / "postgres"),
                "-m",
                "fast",
                "-w",
                "stop",
            ],
            check=True,
        )

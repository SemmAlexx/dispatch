"""Own both native processes and a disposable database for browser verification."""

import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from testing import isolated_database
from opsrelay.db import Database
from opsrelay.security import Vault
from opsrelay.store import Store


def main():
    admin_path = os.environ.get("OPSRELAY_TEST_ADMIN_CONFIG")
    if not admin_path:
        raise RuntimeError(
            "Set OPSRELAY_TEST_ADMIN_CONFIG to the private local test admin configuration."
        )
    admin = json.loads(Path(admin_path).read_text())
    directory = ROOT / ".artifacts" / ("browser-" + str(time.time_ns()))
    processes = []
    stop = False

    def interrupted(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGTERM, interrupted)
    with isolated_database(
        admin, directory, port=8916, receiver_port=8917, worker=True
    ) as (settings, config):
        store = Store(Database(settings.database), Vault(settings.data_dir))
        accounts = {}
        for key, person, company in [
            ("owner", "Morgan Lee", "Northstar Supply"),
            ("other", "Blair Reed", "Seabrook Operations"),
        ]:
            password, email = (
                secrets.token_urlsafe(20),
                key + "@" + company.lower().replace(" ", "") + ".example.test",
            )
            user = store.create_workspace(person, email, password, company)
            workspace = store.identity(store.principal(store.session(user)))[
                "workspaces"
            ][0]["id"]
            accounts[key] = {
                "email": email,
                "password": password,
                "workspace_id": str(workspace),
                "user_id": str(user),
            }
        for key, person, role in [
            ("operator", "Avery Stone", "operator"),
            ("viewer", "Jordan Vale", "viewer"),
        ]:
            password, email = secrets.token_urlsafe(20), key + "@northstar.example.test"
            user = store.add_member(
                accounts["owner"]["workspace_id"],
                accounts["owner"]["user_id"],
                person,
                email,
                password,
                role,
            )
            accounts[key] = {
                "email": email,
                "password": password,
                "workspace_id": accounts["owner"]["workspace_id"],
                "user_id": str(user),
            }
        credentials = ROOT / ".artifacts/browser-accounts.json"
        credentials.write_text(json.dumps(accounts, indent=2))
        credentials.chmod(0o600)
        logs = []
        try:
            for command in ["receiver", "serve"]:
                log = (directory / (command + ".log")).open("w")
                logs.append(log)
                processes.append(
                    subprocess.Popen(
                        [
                            str(ROOT / ".venv/bin/python"),
                            "-m",
                            "opsrelay",
                            command,
                            "--config",
                            str(config),
                        ],
                        cwd=ROOT,
                        stdout=log,
                        stderr=log,
                    )
                )
            while not stop:
                if any(process.poll() is not None for process in processes):
                    raise RuntimeError(
                        "A local browser-test service stopped unexpectedly."
                    )
                time.sleep(0.1)
        finally:
            for process in reversed(processes):
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            for log in logs:
                log.close()


if __name__ == "__main__":
    main()

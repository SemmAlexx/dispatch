"""Run the app and reference receiver together; PostgreSQL is managed separately."""

import argparse
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=ROOT / ".opsrelay/config.json")
    args = parser.parse_args()
    if not args.config.is_file():
        parser.error(
            "Initialize the private local database/configuration first; see README."
        )
    stopping = False
    processes = []

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        for command in ["receiver", "serve"]:
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "opsrelay",
                        command,
                        "--config",
                        str(args.config.resolve()),
                    ],
                    cwd=ROOT,
                )
            )
        while not stopping:
            if any(process.poll() is not None for process in processes):
                raise RuntimeError(
                    "A local service stopped. Inspect its startup message; no database was reset."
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


if __name__ == "__main__":
    main()

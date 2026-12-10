import argparse
from pathlib import Path
import uvicorn
from .config import Settings


def main():
    parser = argparse.ArgumentParser(description="OpsRelay local reference application")
    parser.add_argument(
        "command", choices=["serve", "receiver"], nargs="?", default="serve"
    )
    parser.add_argument("--config", type=Path, default=Path(".opsrelay/config.json"))
    parser.add_argument("--port", type=int)
    parser.add_argument("--receiver-port", type=int)
    parser.add_argument("--no-worker", action="store_true")
    args = parser.parse_args()
    overrides = {}
    if args.port:
        overrides["port"] = args.port
    if args.receiver_port:
        overrides["receiver_port"] = args.receiver_port
    if args.no_worker:
        overrides["worker_enabled"] = False
    settings = Settings.load(args.config, **overrides)
    if not all(
        1024 <= port <= 65535 for port in [settings.port, settings.receiver_port]
    ):
        parser.error("Use ports between 1024 and 65535.")
    if args.command == "receiver":
        from .receiver import create_receiver

        app = create_receiver(settings)
        port = settings.receiver_port
    else:
        from .app import create_app

        app, port = create_app(settings), settings.port
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    main()

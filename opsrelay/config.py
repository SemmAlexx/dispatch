from dataclasses import dataclass
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database: dict
    data_dir: Path
    port: int = 8796
    receiver_port: int = 8797
    cookie_secure: bool = False
    worker_enabled: bool = True
    lease_seconds: int = 15
    retry_delays: tuple = (1, 3)

    @property
    def origin(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def receiver_url(self):
        return f"http://127.0.0.1:{self.receiver_port}/deliveries"

    @classmethod
    def load(cls, path, **overrides):
        value = json.loads(Path(path).read_text())
        value["data_dir"] = Path(value["data_dir"]).resolve()
        return cls(**(value | overrides))

import hashlib
import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class OrderEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    event_id: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    order_number: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    customer: str = Field(min_length=2, max_length=80)
    amount_cents: int = Field(strict=True, gt=0, le=100000000)
    currency: Literal["USD"] = "USD"
    scenario: Literal["success", "transient", "permanent", "timeout_once"] = "success"


def canonical(value):
    return json.dumps(
        value, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode()


def payload_digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class DomainError(ValueError):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status

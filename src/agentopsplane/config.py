from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Credential:
    tenant_id: str
    subject: str
    roles: frozenset[str] = frozenset({"agent"})


@dataclass(frozen=True)
class ModelPrice:
    input_per_1m: Decimal
    output_per_1m: Decimal


@dataclass(frozen=True)
class Settings:
    database_path: str = "./data/agentopsplane.db"
    credentials: dict[str, Credential] = field(default_factory=dict)
    model_prices: dict[str, ModelPrice] = field(default_factory=dict)
    max_preview_chars: int = 2_000

    @classmethod
    def from_env(cls) -> "Settings":
        raw_credentials = os.getenv("AGENTOPSPLANE_API_KEYS_JSON")
        if raw_credentials:
            parsed_credentials = _parse_json_object(raw_credentials, "AGENTOPSPLANE_API_KEYS_JSON")
            credentials = {
                str(api_key): Credential(
                    tenant_id=str(value["tenant_id"]),
                    subject=str(value["subject"]),
                    roles=frozenset(str(role) for role in value.get("roles", ["agent"])),
                )
                for api_key, value in parsed_credentials.items()
            }
        else:
            # Deliberately local-only. Production deployments should configure
            # unique per-service keys or put an OIDC/API gateway in front.
            credentials = {
                "local-dev-key": Credential("local", "local-admin", frozenset({"admin"}))
            }

        raw_prices = os.getenv("AGENTOPSPLANE_MODEL_PRICING_JSON", "{}")
        parsed_prices = _parse_json_object(raw_prices, "AGENTOPSPLANE_MODEL_PRICING_JSON")
        prices = {
            key.lower(): ModelPrice(
                input_per_1m=Decimal(str(value["input_per_1m"])),
                output_per_1m=Decimal(str(value["output_per_1m"])),
            )
            for key, value in parsed_prices.items()
        }
        for model, price in prices.items():
            if price.input_per_1m < 0 or price.output_per_1m < 0:
                raise ValueError(f"Model prices must be non-negative: {model}")

        return cls(
            database_path=os.getenv("AGENTOPSPLANE_DATABASE_PATH", "./data/agentopsplane.db"),
            credentials=credentials,
            model_prices=prices,
        )


def _parse_json_object(raw: str, setting_name: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{setting_name} must contain valid JSON") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{setting_name} must be a JSON object")
    return value


def ensure_database_parent(database_path: str) -> None:
    if database_path != ":memory:":
        Path(database_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

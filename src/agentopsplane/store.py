from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from agentopsplane.db import connect


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def json_dump(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True, default=str)


def row_dict(row: Any) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def append_audit(
    connection: Any,
    tenant_id: str,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    connection.execute(
        """INSERT INTO audit_log
           (tenant_id, actor, action, entity_type, entity_id, details_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (tenant_id, actor, action, entity_type, entity_id, json_dump(details or {}), utc_now()),
    )


def load_run(database_path: str, tenant_id: str, run_id: str) -> dict[str, Any] | None:
    with connect(database_path) as connection:
        run = connection.execute(
            "SELECT * FROM runs WHERE tenant_id = ? AND id = ?", (tenant_id, run_id)
        ).fetchone()
        if run is None:
            return None
        spans = connection.execute(
            "SELECT * FROM spans WHERE tenant_id = ? AND run_id = ? ORDER BY started_at, rowid",
            (tenant_id, run_id),
        ).fetchall()
        events = connection.execute(
            "SELECT * FROM events WHERE tenant_id = ? AND run_id = ? ORDER BY id",
            (tenant_id, run_id),
        ).fetchall()
    result = dict(run)
    result["spans"] = [_decode_span(dict(item)) for item in spans]
    result["events"] = [
        {**dict(item), "payload": json.loads(item["payload_json"])} for item in events
    ]
    result["cost_usd"] = _sum_cost(spans)
    result["unpriced_spans"] = sum(1 for span in spans if span["kind"] == "llm" and span["cost_usd"] is None)
    return result


def _decode_span(span: dict[str, Any]) -> dict[str, Any]:
    span["attributes"] = json.loads(span.pop("attributes_json"))
    return span


def _sum_cost(spans: Any) -> str | None:
    values = [Decimal(row["cost_usd"]) for row in spans if row["cost_usd"] is not None]
    if not values:
        return None
    return str(sum(values, Decimal("0")))

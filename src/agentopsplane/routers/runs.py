from __future__ import annotations

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from agentopsplane.db import connect
from agentopsplane.dependencies import database, ensure_run
from agentopsplane.pricing import calculate_cost
from agentopsplane.schemas import RunCreate, SpanCreate
from agentopsplane.security import (
    Principal,
    get_principal,
    redact_text,
    redact_value,
    require_agent_or_admin,
)
from agentopsplane.store import append_audit, json_dump, load_run, new_id, row_dict, utc_now

router = APIRouter(prefix="/v1", tags=["runs and traces"])


@router.post("/runs", status_code=status.HTTP_201_CREATED)
def create_run(
    payload: RunCreate,
    db_path: str = Depends(database),
    principal: Principal = Depends(require_agent_or_admin),
):
    with connect(db_path) as connection:
        existing = connection.execute(
            "SELECT * FROM runs WHERE tenant_id = ? AND external_run_id = ?",
            (principal.tenant_id, payload.external_run_id),
        ).fetchone()
        if existing:
            same_request = (
                existing["agent_name"] == payload.agent_name
                and existing["framework"] == payload.framework
                and existing["model"] == payload.model
                and existing["budget_usd"] == (str(payload.budget_usd) if payload.budget_usd is not None else None)
            )
            original_metadata = connection.execute(
                "SELECT payload_json FROM events WHERE tenant_id = ? AND run_id = ? AND event_type = 'run.created' ORDER BY id LIMIT 1",
                (principal.tenant_id, existing["id"]),
            ).fetchone()
            same_request = same_request and original_metadata is not None and original_metadata["payload_json"] == json_dump(redact_value(payload.metadata))
            if not same_request:
                raise HTTPException(status_code=409, detail="Idempotency key was already used with a different run definition")
            return {"created": False, "run": row_dict(existing)}
        if "admin" not in principal.roles and principal.subject != payload.agent_name:
            raise HTTPException(status_code=403, detail="Agent name must match credential subject")
        run_id = new_id("run")
        now = utc_now()
        connection.execute(
            """INSERT INTO runs
               (id, tenant_id, external_run_id, agent_name, framework, model, status,
                budget_usd, created_at) VALUES (?, ?, ?, ?, ?, ?, 'running', ?, ?)""",
            (run_id, principal.tenant_id, payload.external_run_id, payload.agent_name,
             payload.framework, payload.model,
             str(payload.budget_usd) if payload.budget_usd is not None else None, now),
        )
        append_audit(connection, principal.tenant_id, principal.subject, "run.created", "run", run_id,
                     {"agent_name": payload.agent_name, "framework": payload.framework})
        connection.execute(
            "INSERT INTO events (tenant_id, run_id, event_type, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (principal.tenant_id, run_id, "run.created", json_dump(redact_value(payload.metadata)), now),
        )
        run = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return {"created": True, "run": row_dict(run)}


@router.get("/runs")
def list_runs(
    limit: int = Query(default=50, ge=1, le=200),
    db_path: str = Depends(database),
    principal: Principal = Depends(get_principal),
):
    with connect(db_path) as connection:
        rows = connection.execute(
            "SELECT * FROM runs WHERE tenant_id = ? ORDER BY created_at DESC LIMIT ?",
            (principal.tenant_id, limit),
        ).fetchall()
    return {"runs": [row_dict(row) for row in rows]}


@router.get("/runs/{run_id}")
def get_run(run_id: str, db_path: str = Depends(database), principal: Principal = Depends(get_principal)):
    run = load_run(db_path, principal.tenant_id, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.post("/runs/{run_id}/spans", status_code=status.HTTP_201_CREATED)
def record_span(
    run_id: str,
    payload: SpanCreate,
    request: Request,
    db_path: str = Depends(database),
    principal: Principal = Depends(require_agent_or_admin),
):
    settings = request.app.state.settings
    with connect(db_path) as connection:
        run = ensure_run(connection, principal.tenant_id, run_id)
        if "admin" not in principal.roles and principal.subject != run["agent_name"]:
            raise HTTPException(status_code=403, detail="Credential subject does not own this run")
        if run["status"] != "running":
            raise HTTPException(status_code=409, detail="Cannot add spans to a finished run")
        if payload.parent_span_id:
            parent = connection.execute(
                "SELECT id FROM spans WHERE tenant_id = ? AND run_id = ? AND id = ?",
                (principal.tenant_id, run_id, payload.parent_span_id),
            ).fetchone()
            if parent is None:
                raise HTTPException(status_code=422, detail="Parent span must exist in the same run")
        duplicate = connection.execute(
            "SELECT id FROM spans WHERE tenant_id = ? AND run_id = ? AND id = ?",
            (principal.tenant_id, run_id, payload.span_id),
        ).fetchone()
        if duplicate:
            raise HTTPException(status_code=409, detail="Span id already exists for this run")
        cost = (calculate_cost(run["model"], payload.input_tokens, payload.output_tokens, settings.model_prices)
                if payload.kind == "llm" else None)
        span_id = payload.span_id
        connection.execute(
            """INSERT INTO spans
               (id, tenant_id, run_id, parent_span_id, name, kind, status, started_at, ended_at,
                input_tokens, output_tokens, cost_usd, input_preview, output_preview, error, attributes_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (span_id, principal.tenant_id, run_id, payload.parent_span_id, payload.name, payload.kind,
             payload.status, payload.started_at, payload.ended_at, payload.input_tokens,
             payload.output_tokens, str(cost) if cost is not None else None,
             redact_text(payload.input_preview, settings.max_preview_chars),
             redact_text(payload.output_preview, settings.max_preview_chars),
             redact_text(payload.error, settings.max_preview_chars),
             json_dump(redact_value(payload.attributes, settings.max_preview_chars))),
        )
        connection.execute(
            "INSERT INTO events (tenant_id, run_id, span_id, event_type, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (principal.tenant_id, run_id, span_id, "span.recorded",
             json_dump({"name": payload.name, "kind": payload.kind, "status": payload.status}), utc_now()),
        )
        cost_rows = connection.execute(
            "SELECT kind, cost_usd FROM spans WHERE tenant_id = ? AND run_id = ?",
            (principal.tenant_id, run_id),
        ).fetchall()
        total_cost = sum(
            (Decimal(row["cost_usd"]) for row in cost_rows if row["cost_usd"] is not None),
            Decimal("0"),
        )
        has_unpriced_llm = any(row["kind"] == "llm" and row["cost_usd"] is None for row in cost_rows)
        if run["budget_usd"] is not None:
            if has_unpriced_llm:
                new_status = "cost_unpriced"
            elif total_cost > Decimal(run["budget_usd"]):
                new_status = "budget_exceeded"
            else:
                new_status = "running"
            connection.execute("UPDATE runs SET status = ? WHERE tenant_id = ? AND id = ?",
                               (new_status, principal.tenant_id, run_id))
    return {"span_id": span_id, "cost_usd": str(cost) if cost is not None else None}


@router.post("/runs/{run_id}/finish")
def finish_run(
    run_id: str,
    outcome: Literal["succeeded", "failed", "cancelled"] = "succeeded",
    db_path: str = Depends(database),
    principal: Principal = Depends(require_agent_or_admin),
):
    with connect(db_path) as connection:
        run = ensure_run(connection, principal.tenant_id, run_id)
        if "admin" not in principal.roles and principal.subject != run["agent_name"]:
            raise HTTPException(status_code=403, detail="Credential subject does not own this run")
        if run["status"] == "running":
            connection.execute("UPDATE runs SET status = ?, ended_at = ? WHERE tenant_id = ? AND id = ?",
                               (outcome, utc_now(), principal.tenant_id, run_id))
            append_audit(connection, principal.tenant_id, principal.subject, "run.finished", "run", run_id,
                         {"outcome": outcome})
        elif run["status"] not in {outcome, "budget_exceeded", "cost_unpriced"}:
            raise HTTPException(status_code=409, detail="Run has already finished")
        elif run["status"] == "running":
            pass
    return {"run_id": run_id, "status": outcome if run["status"] == "running" else run["status"]}

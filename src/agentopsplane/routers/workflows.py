from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status

from agentopsplane.db import connect
from agentopsplane.dependencies import database, ensure_workflow
from agentopsplane.schemas import WorkflowCreate, WorkflowStepFailure, WorkflowStepResult
from agentopsplane.security import (
    Principal,
    get_principal,
    redact_text,
    redact_value,
    require_agent_or_admin,
)
from agentopsplane.store import append_audit, json_dump, new_id, row_dict, utc_now

router = APIRouter(prefix="/v1/workflows", tags=["durable workflows"])


def _workflow_snapshot(connection, tenant_id: str, workflow_id: str):
    workflow = connection.execute("SELECT * FROM workflows WHERE tenant_id = ? AND id = ?",
                                  (tenant_id, workflow_id)).fetchone()
    if workflow is None:
        return None
    steps = connection.execute("SELECT * FROM workflow_steps WHERE tenant_id = ? AND workflow_id = ? ORDER BY rowid",
                               (tenant_id, workflow_id)).fetchall()
    decoded = []
    for step in steps:
        item = row_dict(step)
        item["result"] = json.loads(item.pop("result_json")) if item["result_json"] else None
        decoded.append(item)
    return {"workflow": row_dict(workflow), "steps": decoded}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workflow(payload: WorkflowCreate, db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        existing = connection.execute("SELECT * FROM workflows WHERE tenant_id = ? AND idempotency_key = ?",
                                      (principal.tenant_id, payload.idempotency_key)).fetchone()
        if existing:
            snapshot = _workflow_snapshot(connection, principal.tenant_id, existing["id"])
            prior_steps = snapshot["steps"]
            requested_steps = [step.model_dump() for step in payload.steps]
            comparable_prior = [
                {"key": item["step_key"], "action": item["action"],
                 "max_attempts": item["max_attempts"], "compensation": item["compensation"]}
                for item in prior_steps
            ]
            if snapshot["workflow"]["name"] != payload.name or comparable_prior != requested_steps:
                raise HTTPException(status_code=409, detail="Idempotency key was already used with a different workflow definition")
            return {"created": False, **snapshot}
        keys = [step.key for step in payload.steps]
        if len(keys) != len(set(keys)):
            raise HTTPException(status_code=422, detail="Workflow step keys must be unique")
        workflow_id = new_id("wf")
        now = utc_now()
        connection.execute(
            "INSERT INTO workflows (id, tenant_id, idempotency_key, name, status, created_at, updated_at) VALUES (?, ?, ?, ?, 'pending', ?, ?)",
            (workflow_id, principal.tenant_id, payload.idempotency_key, payload.name, now, now),
        )
        for step in payload.steps:
            connection.execute(
                """INSERT INTO workflow_steps
                   (id, tenant_id, workflow_id, step_key, action, status, attempts, max_attempts, compensation)
                   VALUES (?, ?, ?, ?, ?, 'pending', 0, ?, ?)""",
                (new_id("step"), principal.tenant_id, workflow_id, step.key, step.action,
                 step.max_attempts, step.compensation),
            )
        append_audit(connection, principal.tenant_id, principal.subject, "workflow.created", "workflow", workflow_id,
                     {"step_count": len(payload.steps)})
        result = _workflow_snapshot(connection, principal.tenant_id, workflow_id)
    return {"created": True, **result}


@router.get("/{workflow_id}")
def get_workflow(workflow_id: str, db_path: str = Depends(database), principal: Principal = Depends(get_principal)):
    with connect(db_path) as connection:
        result = _workflow_snapshot(connection, principal.tenant_id, workflow_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return result


@router.post("/{workflow_id}/start")
def start_workflow(workflow_id: str, db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        workflow = ensure_workflow(connection, principal.tenant_id, workflow_id)
        if workflow["status"] not in {"pending", "running"}:
            raise HTTPException(status_code=409, detail="Workflow is not startable")
        connection.execute("UPDATE workflows SET status = 'running', updated_at = ? WHERE tenant_id = ? AND id = ?",
                           (utc_now(), principal.tenant_id, workflow_id))
    return {"workflow_id": workflow_id, "status": "running"}


def _step(connection, tenant_id: str, workflow_id: str, step_key: str):
    row = connection.execute(
        "SELECT rowid AS _rowid, * FROM workflow_steps WHERE tenant_id = ? AND workflow_id = ? AND step_key = ?",
        (tenant_id, workflow_id, step_key),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Workflow step not found")
    return row


@router.post("/{workflow_id}/steps/{step_key}/start")
def start_step(workflow_id: str, step_key: str, db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        workflow = ensure_workflow(connection, principal.tenant_id, workflow_id)
        if workflow["status"] != "running":
            raise HTTPException(status_code=409, detail="Workflow is not running")
        step = _step(connection, principal.tenant_id, workflow_id, step_key)
        prior = connection.execute(
            "SELECT step_key, status FROM workflow_steps WHERE tenant_id = ? AND workflow_id = ? AND rowid < ? AND status != 'completed'",
            (principal.tenant_id, workflow_id, step["_rowid"]),
        ).fetchone()
        if prior:
            raise HTTPException(status_code=409, detail=f"Step {prior['step_key']} must complete first")
        if step["status"] not in {"pending", "running"} or step["attempts"] >= step["max_attempts"]:
            raise HTTPException(status_code=409, detail="Step cannot be started")
        connection.execute("UPDATE workflow_steps SET status = 'running', attempts = attempts + 1 WHERE id = ?",
                           (step["id"],))
        connection.execute("UPDATE workflows SET updated_at = ? WHERE id = ?", (utc_now(), workflow_id))
    return {"workflow_id": workflow_id, "step_key": step_key, "step_status": "running"}


@router.post("/{workflow_id}/steps/{step_key}/complete")
def complete_step(workflow_id: str, step_key: str, payload: WorkflowStepResult,
                  db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        ensure_workflow(connection, principal.tenant_id, workflow_id)
        step = _step(connection, principal.tenant_id, workflow_id, step_key)
        if step["status"] != "running":
            raise HTTPException(status_code=409, detail="Step is not running")
        connection.execute("UPDATE workflow_steps SET status = 'completed', result_json = ?, last_error = NULL WHERE id = ?",
                           (json_dump(redact_value(payload.result)), step["id"]))
        remaining = connection.execute(
            "SELECT COUNT(*) AS count FROM workflow_steps WHERE tenant_id = ? AND workflow_id = ? AND status != 'completed'",
            (principal.tenant_id, workflow_id),
        ).fetchone()["count"]
        next_status = "succeeded" if remaining == 0 else "running"
        connection.execute("UPDATE workflows SET status = ?, updated_at = ? WHERE id = ?",
                           (next_status, utc_now(), workflow_id))
        append_audit(connection, principal.tenant_id, principal.subject, "workflow.step.completed", "workflow",
                     workflow_id, {"step_key": step_key})
    return {"workflow_id": workflow_id, "step_key": step_key, "step_status": "completed", "workflow_status": next_status}


@router.post("/{workflow_id}/steps/{step_key}/fail")
def fail_step(workflow_id: str, step_key: str, payload: WorkflowStepFailure,
              db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        ensure_workflow(connection, principal.tenant_id, workflow_id)
        step = _step(connection, principal.tenant_id, workflow_id, step_key)
        if step["status"] != "running":
            raise HTTPException(status_code=409, detail="Step is not running")
        can_retry = step["attempts"] < step["max_attempts"]
        step_status = "pending" if can_retry else "failed"
        connection.execute("UPDATE workflow_steps SET status = ?, last_error = ? WHERE id = ?",
                           (step_status, redact_text(payload.error, 2_000), step["id"]))
        compensation = []
        workflow_status = "running" if can_retry else "failed"
        if not can_retry:
            completed = connection.execute(
                "SELECT compensation FROM workflow_steps WHERE tenant_id = ? AND workflow_id = ? AND status = 'completed' AND compensation IS NOT NULL ORDER BY rowid DESC",
                (principal.tenant_id, workflow_id),
            ).fetchall()
            compensation = [row["compensation"] for row in completed]
        connection.execute("UPDATE workflows SET status = ?, updated_at = ? WHERE id = ?",
                           (workflow_status, utc_now(), workflow_id))
        append_audit(connection, principal.tenant_id, principal.subject, "workflow.step.failed", "workflow",
                     workflow_id, {"step_key": step_key, "retryable": can_retry})
    return {"workflow_id": workflow_id, "step_key": step_key, "step_status": step_status,
            "workflow_status": workflow_status, "compensations_to_run_in_reverse_order": compensation}


@router.post("/{workflow_id}/recover")
def recover_workflow(workflow_id: str, db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        ensure_workflow(connection, principal.tenant_id, workflow_id)
        rows = connection.execute("SELECT * FROM workflow_steps WHERE tenant_id = ? AND workflow_id = ? AND status = 'running'",
                                  (principal.tenant_id, workflow_id)).fetchall()
        requeued = []
        exhausted = []
        for step in rows:
            if step["attempts"] < step["max_attempts"]:
                connection.execute("UPDATE workflow_steps SET status = 'pending' WHERE id = ?", (step["id"],))
                requeued.append(step["step_key"])
            else:
                connection.execute("UPDATE workflow_steps SET status = 'failed', last_error = 'worker interrupted after final attempt' WHERE id = ?",
                                   (step["id"],))
                exhausted.append(step["step_key"])
        new_status = "failed" if exhausted else "running"
        connection.execute("UPDATE workflows SET status = ?, updated_at = ? WHERE id = ?",
                           (new_status, utc_now(), workflow_id))
        append_audit(connection, principal.tenant_id, principal.subject, "workflow.recovered", "workflow",
                     workflow_id, {"requeued": requeued, "exhausted": exhausted})
    return {"workflow_id": workflow_id, "requeued": requeued, "exhausted": exhausted, "status": new_status}

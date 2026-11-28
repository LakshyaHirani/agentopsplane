from __future__ import annotations

import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status

from agentopsplane.db import connect
from agentopsplane.dependencies import database, ensure_run
from agentopsplane.schemas import EvaluationCreate, SimulationRequest
from agentopsplane.security import (
    Principal,
    require_admin,
    require_agent_or_admin,
)
from agentopsplane.simulator import build_fault_plan
from agentopsplane.store import append_audit, new_id, utc_now

router = APIRouter(prefix="/v1", tags=["evaluation, simulation and audit"])


@router.post("/evaluations", status_code=status.HTTP_201_CREATED)
def evaluate_run(payload: EvaluationCreate, db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    with connect(db_path) as connection:
        run = ensure_run(connection, principal.tenant_id, payload.run_id)
        spans = connection.execute("SELECT * FROM spans WHERE tenant_id = ? AND run_id = ?",
                                   (principal.tenant_id, payload.run_id)).fetchall()
        tool_names = {row["name"] for row in spans if row["kind"] == "tool"}
        total_cost = Decimal("0")
        has_unpriced = False
        for row in spans:
            if row["cost_usd"] is None and row["kind"] == "llm":
                has_unpriced = True
            elif row["cost_usd"] is not None:
                total_cost += Decimal(row["cost_usd"])
        checks = []
        if payload.require_success:
            checks.append({"name": "run_succeeded", "passed": run["status"] == "succeeded",
                           "actual": run["status"]})
        for name in payload.expected_tool_names:
            checks.append({"name": f"expected_tool:{name}", "passed": name in tool_names})
        for name in payload.forbidden_tool_names:
            checks.append({"name": f"forbidden_tool:{name}", "passed": name not in tool_names})
        if payload.max_cost_usd is not None:
            passed = not has_unpriced and total_cost <= Decimal(str(payload.max_cost_usd))
            checks.append({"name": "cost_within_budget", "passed": passed,
                           "actual_cost_usd": float(total_cost), "unpriced_llm_spans": has_unpriced})
        score = sum(1 for check in checks if check["passed"]) / len(checks) if checks else 1.0
        evaluation_id = new_id("eval")
        connection.execute(
            "INSERT INTO evaluations (id, tenant_id, run_id, status, score, checks_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (evaluation_id, principal.tenant_id, payload.run_id, "passed" if score == 1.0 else "failed",
             score, json.dumps(checks, separators=(",", ":"), sort_keys=True), utc_now()),
        )
        append_audit(connection, principal.tenant_id, principal.subject, "evaluation.created", "evaluation",
                     evaluation_id, {"score": score, "status": "passed" if score == 1.0 else "failed"})
    return {"evaluation_id": evaluation_id, "status": "passed" if score == 1.0 else "failed",
            "score": score, "checks": checks}


@router.post("/simulations/fault-plan")
def create_fault_plan(payload: SimulationRequest, principal: Principal = Depends(require_agent_or_admin)):
    faults = build_fault_plan(payload.points, payload.fault_rate, payload.fault_type, payload.seed)
    return {"seed": payload.seed, "fault_rate": payload.fault_rate,
            "faults": [{"point": fault.point, "fault_type": fault.fault_type,
                        "occurrence": fault.occurrence} for fault in faults]}


@router.get("/audit")
def list_audit(limit: int = 100, db_path: str = Depends(database), principal: Principal = Depends(require_admin)):
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    with connect(db_path) as connection:
        rows = connection.execute(
            "SELECT * FROM audit_log WHERE tenant_id = ? ORDER BY sequence DESC LIMIT ?",
            (principal.tenant_id, limit),
        ).fetchall()
    entries = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("details_json"))
        entries.append(item)
    return {"entries": entries}

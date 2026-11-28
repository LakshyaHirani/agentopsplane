from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status

from agentopsplane.db import connect
from agentopsplane.dependencies import database, ensure_run
from agentopsplane.policy import Policy, evaluate_policies
from agentopsplane.schemas import ApprovalDecision, AuthorizeRequest, PolicyCreate
from agentopsplane.security import (
    Principal,
    get_principal,
    require_admin,
)
from agentopsplane.store import append_audit, new_id, row_dict, utc_now

router = APIRouter(prefix="/v1", tags=["identity and governance"])


def _policy_decision(connection, tenant_id: str, agent_id: str, action: str, resource: str) -> str:
    rows = connection.execute("SELECT * FROM policies WHERE tenant_id = ?", (tenant_id,)).fetchall()
    policies = [Policy(row["agent_pattern"], row["action_pattern"], row["resource_pattern"], row["decision"]) for row in rows]
    return evaluate_policies(policies, agent_id, action, resource)


@router.post("/policies", status_code=status.HTTP_201_CREATED)
def create_policy(payload: PolicyCreate, db_path: str = Depends(database), principal: Principal = Depends(require_admin)):
    policy_id = new_id("pol")
    with connect(db_path) as connection:
        connection.execute(
            """INSERT INTO policies (id, tenant_id, agent_pattern, action_pattern, resource_pattern,
               decision, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (policy_id, principal.tenant_id, payload.agent_pattern, payload.action_pattern,
             payload.resource_pattern, payload.decision, payload.description, utc_now()),
        )
        append_audit(connection, principal.tenant_id, principal.subject, "policy.created", "policy", policy_id,
                     {"decision": payload.decision, "action_pattern": payload.action_pattern})
    return {"policy_id": policy_id, "decision": payload.decision}


@router.get("/policies")
def list_policies(db_path: str = Depends(database), principal: Principal = Depends(require_admin)):
    with connect(db_path) as connection:
        rows = connection.execute("SELECT * FROM policies WHERE tenant_id = ? ORDER BY created_at DESC",
                                  (principal.tenant_id,)).fetchall()
    return {"policies": [row_dict(row) for row in rows]}


@router.delete("/policies/{policy_id}")
def delete_policy(policy_id: str, db_path: str = Depends(database), principal: Principal = Depends(require_admin)):
    with connect(db_path) as connection:
        row = connection.execute("SELECT * FROM policies WHERE tenant_id = ? AND id = ?",
                                  (principal.tenant_id, policy_id)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Policy not found")
        connection.execute("DELETE FROM policies WHERE tenant_id = ? AND id = ?", (principal.tenant_id, policy_id))
        append_audit(connection, principal.tenant_id, principal.subject, "policy.revoked", "policy", policy_id,
                     {"action_pattern": row["action_pattern"]})
    return {"deleted": True, "policy_id": policy_id}


@router.post("/authorize")
def authorize(payload: AuthorizeRequest, db_path: str = Depends(database), principal: Principal = Depends(get_principal)):
    if "admin" not in principal.roles and "agent" not in principal.roles:
        raise HTTPException(status_code=403, detail="Agent or admin role required")
    with connect(db_path) as connection:
        run = None
        if payload.run_id:
            run = ensure_run(connection, principal.tenant_id, payload.run_id)
            if run["agent_name"] != payload.agent_id:
                raise HTTPException(status_code=403, detail="Agent identity does not match the run")
            if "admin" not in principal.roles and principal.subject != run["agent_name"]:
                raise HTTPException(status_code=403, detail="Credential subject does not own this run")
            if run["budget_usd"] is not None:
                cost_rows = connection.execute(
                    "SELECT kind, cost_usd FROM spans WHERE tenant_id = ? AND run_id = ?",
                    (principal.tenant_id, payload.run_id),
                ).fetchall()
                if any(row["kind"] == "llm" and row["cost_usd"] is None for row in cost_rows):
                    return {"decision": "denied", "reason": "run_cost_cannot_be_enforced"}
                total_cost = sum(
                    (Decimal(row["cost_usd"]) for row in cost_rows if row["cost_usd"] is not None),
                    Decimal("0"),
                )
                if total_cost > Decimal(run["budget_usd"]):
                    return {"decision": "denied", "reason": "run_budget_exceeded"}
            if run["status"] != "running":
                return {"decision": "denied", "reason": "run_not_running"}
        elif "admin" not in principal.roles and principal.subject != payload.agent_id:
            raise HTTPException(status_code=403, detail="Agent identity does not match credential subject")

        decision = _policy_decision(connection, principal.tenant_id, payload.agent_id, payload.action, payload.resource)
        if decision == "denied":
            return {"decision": "denied", "reason": "policy_evaluation"}

        if payload.approval_id:
            approval = connection.execute(
                "SELECT * FROM approvals WHERE tenant_id = ? AND id = ?",
                (principal.tenant_id, payload.approval_id),
            ).fetchone()
            if (decision != "approval_required" or approval is None or approval["status"] != "approved"
                    or approval["agent_id"] != payload.agent_id or approval["action"] != payload.action
                    or approval["resource"] != payload.resource or approval["run_id"] != payload.run_id):
                return {"decision": "denied", "reason": "approval_not_valid_for_action"}
            return {"decision": "allowed", "reason": "approved_by_human", "approval_id": payload.approval_id}

        if decision == "allowed":
            return {"decision": "allowed", "reason": "policy_allow"}

        approval_id = new_id("apr")
        connection.execute(
            """INSERT INTO approvals
               (id, tenant_id, run_id, agent_id, action, resource, status, requester, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
            (approval_id, principal.tenant_id, payload.run_id, payload.agent_id,
             payload.action, payload.resource, principal.subject, utc_now()),
        )
        append_audit(connection, principal.tenant_id, principal.subject, "approval.requested", "approval", approval_id,
                     {"action": payload.action, "resource": payload.resource})
        return {"decision": "approval_required", "approval_id": approval_id}


@router.get("/approvals")
def list_approvals(db_path: str = Depends(database), principal: Principal = Depends(require_admin)):
    with connect(db_path) as connection:
        rows = connection.execute("SELECT * FROM approvals WHERE tenant_id = ? ORDER BY created_at DESC",
                                  (principal.tenant_id,)).fetchall()
    return {"approvals": [row_dict(row) for row in rows]}


@router.post("/approvals/{approval_id}/decision")
def decide_approval(approval_id: str, payload: ApprovalDecision, db_path: str = Depends(database),
                    principal: Principal = Depends(require_admin)):
    with connect(db_path) as connection:
        row = connection.execute("SELECT * FROM approvals WHERE tenant_id = ? AND id = ?",
                                  (principal.tenant_id, approval_id)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Approval not found")
        if row["requester"] == principal.subject:
            raise HTTPException(status_code=403, detail="Requester cannot approve their own request")
        if row["status"] != "pending":
            raise HTTPException(status_code=409, detail="Approval has already been decided")
        connection.execute(
            "UPDATE approvals SET status = ?, approver = ?, reason = ?, decided_at = ? WHERE tenant_id = ? AND id = ?",
            (payload.decision, principal.subject, payload.reason, utc_now(), principal.tenant_id, approval_id),
        )
        append_audit(connection, principal.tenant_id, principal.subject, f"approval.{payload.decision}",
                     "approval", approval_id, {"reason": payload.reason})
    return {"approval_id": approval_id, "status": payload.decision}

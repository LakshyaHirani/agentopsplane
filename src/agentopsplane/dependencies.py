from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import HTTPException, Request

from agentopsplane.config import Settings


def database(request: Request) -> str:
    return request.app.state.database_path


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def ensure_run(connection: Any, tenant_id: str, run_id: str) -> sqlite3.Row:
    row = connection.execute(
        "SELECT * FROM runs WHERE tenant_id = ? AND id = ?", (tenant_id, run_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return row


def ensure_workflow(connection: Any, tenant_id: str, workflow_id: str) -> sqlite3.Row:
    row = connection.execute(
        "SELECT * FROM workflows WHERE tenant_id = ? AND id = ?", (tenant_id, workflow_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return row

from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, status

from agentopsplane.db import connect
from agentopsplane.dependencies import database
from agentopsplane.schemas import ContextCreate, ContextSearch
from agentopsplane.security import Principal, get_principal, require_agent_or_admin
from agentopsplane.store import append_audit, json_dump, new_id, utc_now

router = APIRouter(prefix="/v1/context", tags=["enterprise context"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_context(payload: ContextCreate, db_path: str = Depends(database), principal: Principal = Depends(require_agent_or_admin)):
    document_id = new_id("ctx")
    with connect(db_path) as connection:
        connection.execute(
            """INSERT INTO context_documents
               (id, tenant_id, title, content, visibility, allowed_subjects_json, created_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (document_id, principal.tenant_id, payload.title, payload.content, payload.visibility,
             json_dump(payload.allowed_subjects), principal.subject, utc_now()),
        )
        append_audit(connection, principal.tenant_id, principal.subject, "context.created", "context", document_id,
                     {"visibility": payload.visibility})
    return {"document_id": document_id, "visibility": payload.visibility}


@router.post("/search")
def search_context(payload: ContextSearch, db_path: str = Depends(database), principal: Principal = Depends(get_principal)):
    terms = [term for term in re.findall(r"[a-z0-9_]+", payload.query.lower()) if len(term) > 1]
    if not terms:
        return {"results": []}
    with connect(db_path) as connection:
        rows = connection.execute("SELECT * FROM context_documents WHERE tenant_id = ?",
                                  (principal.tenant_id,)).fetchall()
    results = []
    for row in rows:
        allowed = row["visibility"] == "tenant" or principal.subject in json.loads(row["allowed_subjects_json"])
        if not allowed:
            continue
        haystack = f"{row['title']} {row['content']}".lower()
        score = sum(haystack.count(term) for term in set(terms))
        if score:
            results.append({"document_id": row["id"], "title": row["title"],
                            "content": row["content"], "score": score,
                            "trust": "untrusted_external_context"})
    results.sort(key=lambda item: (-item["score"], item["title"].lower()))
    return {"results": results[:payload.limit]}

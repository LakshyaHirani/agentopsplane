from __future__ import annotations

import time
import uuid
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any

import httpx


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class AgentOpsPlaneClient:
    """Small, framework-neutral Python client for recording agent executions."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 10.0) -> None:
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"X-AgentOpsPlane-Key": api_key},
            timeout=timeout,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "AgentOpsPlaneClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def start_run(
        self,
        agent_name: str,
        framework: str = "custom",
        model: str | None = None,
        budget_usd: float | None = None,
        external_run_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> "AgentRun":
        response = self._http.post(
            "/v1/runs",
            json={
                "external_run_id": external_run_id or _id("external"),
                "agent_name": agent_name,
                "framework": framework,
                "model": model,
                "budget_usd": budget_usd,
                "metadata": metadata or {},
            },
        )
        response.raise_for_status()
        return AgentRun(self, response.json()["run"]["id"])


class AgentRun:
    def __init__(self, client: AgentOpsPlaneClient, run_id: str) -> None:
        self.client = client
        self.run_id = run_id

    def span(
        self,
        name: str,
        kind: str = "other",
        parent_span_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> "SpanRecorder":
        return SpanRecorder(self, name, kind, parent_span_id, attributes or {})

    def finish(self, outcome: str = "succeeded") -> None:
        response = self.client._http.post(
            f"/v1/runs/{self.run_id}/finish", params={"outcome": outcome}
        )
        response.raise_for_status()


class SpanRecorder(AbstractContextManager["SpanRecorder"]):
    def __init__(
        self,
        run: AgentRun,
        name: str,
        kind: str,
        parent_span_id: str | None,
        attributes: dict[str, Any],
    ) -> None:
        self.run = run
        self.name = name
        self.kind = kind
        self.parent_span_id = parent_span_id
        self.attributes = attributes
        self.span_id = _id("span")
        self.input_tokens = 0
        self.output_tokens = 0
        self.input_preview: str | None = None
        self.output_preview: str | None = None
        self._started_at = ""
        self._start_perf = 0.0

    def __enter__(self) -> "SpanRecorder":
        self._started_at = _now()
        self._start_perf = time.perf_counter()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> bool:
        del traceback
        elapsed_ms = (time.perf_counter() - self._start_perf) * 1000
        payload = {
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "kind": self.kind,
            "status": "error" if exc is not None else "ok",
            "started_at": self._started_at,
            "ended_at": _now(),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "input_preview": self.input_preview,
            "output_preview": self.output_preview,
            "error": str(exc) if exc is not None else None,
            "attributes": {**self.attributes, "duration_ms": round(elapsed_ms, 3)},
        }
        try:
            response = self.run.client._http.post(
                f"/v1/runs/{self.run.run_id}/spans", json=payload
            )
            response.raise_for_status()
        except Exception as ingest_error:
            if exc is not None:
                # Telemetry failure must not replace the application's exception.
                if hasattr(exc, "add_note"):
                    exc.add_note(f"AgentOpsPlane span ingestion also failed: {ingest_error}")
                return False
            raise
        return False

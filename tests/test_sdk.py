from __future__ import annotations

import httpx
import pytest

from agentopsplane.sdk import AgentRun


class Response:
    def raise_for_status(self):
        return None


class FakeHttp:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def post(self, url, json=None, params=None):
        self.calls.append({"url": url, "json": json, "params": params})
        if self.error:
            raise self.error
        return Response()


class FakeClient:
    def __init__(self, error=None):
        self._http = FakeHttp(error)


def test_sdk_span_records_usage_metadata_and_errors():
    client = FakeClient()
    run = AgentRun(client, "run-123")
    with run.span("call-search", kind="tool", attributes={"connector": "web"}) as span:
        span.input_preview = "query"
        span.output_preview = "three results"
        span.input_tokens = 10
    payload = client._http.calls[0]["json"]
    assert client._http.calls[0]["url"] == "/v1/runs/run-123/spans"
    assert payload["name"] == "call-search"
    assert payload["status"] == "ok"
    assert payload["input_tokens"] == 10
    assert payload["attributes"]["connector"] == "web"
    assert payload["attributes"]["duration_ms"] >= 0


def test_sdk_does_not_mask_application_exception_when_telemetry_fails():
    fake = FakeClient(error=httpx.ConnectError("telemetry service unavailable"))
    run = AgentRun(fake, "run-456")
    with pytest.raises(RuntimeError, match="business operation failed") as captured:
        with run.span("call-tool", kind="tool"):
            raise RuntimeError("business operation failed")
    assert len(fake._http.calls) == 1
    assert any("AgentOpsPlane span ingestion also failed" in note for note in getattr(captured.value, "__notes__", []))


def test_sdk_run_finish_posts_outcome():
    client = FakeClient()
    run = AgentRun(client, "run-789")
    run.finish("cancelled")
    assert client._http.calls[0] == {
        "url": "/v1/runs/run-789/finish",
        "json": None,
        "params": {"outcome": "cancelled"},
    }

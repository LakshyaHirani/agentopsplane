from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from agentopsplane.api import create_app
from agentopsplane.config import Credential, ModelPrice, Settings


@pytest.fixture()
def setup_client(tmp_path):
    credentials = {
        "alpha-admin": Credential("alpha", "admin-alpha", frozenset({"admin"})),
        "alpha-agent": Credential("alpha", "research-agent", frozenset({"agent"})),
        "alpha-approver": Credential("alpha", "security-lead", frozenset({"admin"})),
        "beta-admin": Credential("beta", "admin-beta", frozenset({"admin"})),
        "alpha-viewer": Credential("alpha", "viewer-alpha", frozenset({"viewer"})),
        "alpha-other-agent": Credential("alpha", "other-agent", frozenset({"agent"})),
    }
    settings = Settings(
        database_path=str(tmp_path / "agentopsplane-test.db"),
        credentials=credentials,
        model_prices={
            "openai:test-model": ModelPrice(Decimal("1"), Decimal("2"))
        },
    )
    app = create_app(settings=settings)
    with TestClient(app) as client:
        yield client


def auth(key: str = "alpha-agent") -> dict[str, str]:
    return {"X-AgentOpsPlane-Key": key}

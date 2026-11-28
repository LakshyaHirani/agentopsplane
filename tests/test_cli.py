from __future__ import annotations

import sys

from agentopsplane import cli


def test_cli_forwards_host_port_and_reload(monkeypatch):
    captured = {}
    monkeypatch.setattr(sys, "argv", ["agentopsplane", "--host", "0.0.0.0", "--port", "9999", "--reload"])
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kwargs: captured.update(app=app, **kwargs))

    cli.main()

    assert captured == {
        "app": "agentopsplane.api:app",
        "host": "0.0.0.0",
        "port": 9999,
        "reload": True,
    }

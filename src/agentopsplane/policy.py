from __future__ import annotations

import fnmatch
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    agent_pattern: str
    action_pattern: str
    resource_pattern: str
    decision: str


def evaluate_policies(
    policies: Iterable[Policy], agent_id: str, action: str, resource: str
) -> str:
    """Evaluate matching policy rules with deny > approval > allow precedence.

    No matching policy is a deny. This is intentionally fail-closed.
    """
    matches = [
        item
        for item in policies
        if fnmatch.fnmatchcase(agent_id, item.agent_pattern)
        and fnmatch.fnmatchcase(action, item.action_pattern)
        and fnmatch.fnmatchcase(resource, item.resource_pattern)
    ]
    decisions = {item.decision for item in matches}
    if "deny" in decisions:
        return "denied"
    if "approval" in decisions:
        return "approval_required"
    if "allow" in decisions:
        return "allowed"
    return "denied"

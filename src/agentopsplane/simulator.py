from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class PlannedFault:
    point: str
    fault_type: str
    occurrence: int


def build_fault_plan(
    points: list[str], fault_rate: float, fault_type: str, seed: int
) -> list[PlannedFault]:
    """Create a deterministic fault plan suitable for reproducible agent tests."""
    generator = random.Random(seed)
    planned: list[PlannedFault] = []
    for index, point in enumerate(points):
        if generator.random() < fault_rate:
            planned.append(PlannedFault(point, fault_type, index + 1))
    return planned

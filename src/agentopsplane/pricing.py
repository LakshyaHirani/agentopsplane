from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from agentopsplane.config import ModelPrice


def calculate_cost(
    model: str | None,
    input_tokens: int,
    output_tokens: int,
    prices: dict[str, ModelPrice],
) -> Decimal | None:
    """Return USD cost, or None when pricing for the model is not configured.

    Pricing is deliberately explicit and operator-controlled. Provider prices
    change; silently embedding stale rates would make budgets misleading.
    """
    if not model:
        return None
    price = prices.get(model.lower())
    if price is None:
        return None
    cost = (
        Decimal(input_tokens) * price.input_per_1m
        + Decimal(output_tokens) * price.output_per_1m
    ) / Decimal(1_000_000)
    return cost.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)

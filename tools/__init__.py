"""Tool registry — each tool lives in its own module; build_all wires them to a run context."""
from __future__ import annotations

from tools import (
    check_refund_policy,
    escalate_to_human,
    lookup_customer,
    lookup_order,
    process_refund,
)
from tools.context import RunContext


def build_all(ctx: RunContext) -> list:
    """Return the 5 LangChain tools bound to this run's context, in a sensible order."""
    return [
        lookup_customer.build(ctx),
        lookup_order.build(ctx),
        check_refund_policy.build(ctx),
        process_refund.build(ctx),
        escalate_to_human.build(ctx),
    ]

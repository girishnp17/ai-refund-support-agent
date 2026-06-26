"""Tool: check_refund_policy — deterministic policy validation (the "hold the line" core).

Delegates to the pure rule engine (policy/engine.py). The LLM must call this before
deciding; the verdict is recorded on the run context so process_refund can be gated on it.
"""
from __future__ import annotations

import json

from langchain_core.tools import tool

from policy.engine import evaluate
from tools._helpers import get_order
from tools.context import RunContext


def build(ctx: RunContext):
    @tool
    def check_refund_policy(order_id: str, reason: str = "") -> str:
        """Validate an order against the refund policy. Returns the decision
        (APPROVE / DENY / ESCALATE) with rule-by-rule results and an explanation.
        You MUST call this before deciding, and you may only refund if it returns APPROVE."""
        order = get_order(ctx.db, ctx.customer["id"], order_id)
        if order is None:
            return json.dumps({"error": f"No order {order_id} found for this customer."})
        verdict = evaluate(order.as_dict(), ctx.customer, reason)
        ctx.verdicts[order_id] = verdict.decision
        ctx.last_verdict = verdict.decision
        return json.dumps(verdict.as_dict())

    return check_refund_policy

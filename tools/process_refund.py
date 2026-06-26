"""Tool: process_refund — execute an APPROVED refund.

Hard guardrail (in code, not prompt): refuses unless check_refund_policy last returned
APPROVE for this order. Writes a refund row and marks the order refunded.
"""
from __future__ import annotations

import json

from langchain_core.tools import tool

from db.models import Refund
from policy.engine import APPROVE
from tools._helpers import get_order
from tools.context import RunContext


def process_refund_logic(db, order, amount: float) -> dict:
    """Execute the refund: enforce one-per-order, clamp to item total, write the row."""
    if order.status == "refunded":
        return {"error": f"Order {order.id} is already refunded (one refund per order)."}
    refundable = min(amount, order.total)
    order.status = "refunded"
    db.add(Refund(order_id=order.id, amount=refundable))
    db.flush()
    return {
        "ok": True,
        "order_id": order.id,
        "refunded_amount": refundable,
        "currency": order.currency,
        "note": "Shipping fees are non-refundable and were excluded.",
    }


def build(ctx: RunContext):
    @tool
    def process_refund(order_id: str, amount: float) -> str:
        """Process an APPROVED refund for an order. Only allowed after check_refund_policy
        returned APPROVE for that order; refunds the item total (shipping excluded)."""
        if ctx.verdicts.get(order_id) != APPROVE:
            return json.dumps({
                "error": "Blocked: process_refund requires an APPROVE verdict from "
                         "check_refund_policy for this order first."
            })
        order = get_order(ctx.db, ctx.customer["id"], order_id)
        if order is None:
            return json.dumps({"error": f"No order {order_id} found."})
        result = process_refund_logic(ctx.db, order, amount)
        if result.get("ok"):
            ctx.outcome = "APPROVED"
        return json.dumps(result)

    return process_refund

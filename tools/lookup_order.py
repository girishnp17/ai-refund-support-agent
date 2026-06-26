"""Tool: lookup_order — fetch one of the customer's orders by id."""
from __future__ import annotations

import json

from langchain_core.tools import tool

from tools._helpers import get_order
from tools.context import RunContext


def build(ctx: RunContext):
    @tool
    def lookup_order(order_id: str) -> str:
        """Look up one order by id (e.g. ORD-1001): item, dates, amount, status, and flags
        (final-sale, digital/accessed, used, defective)."""
        ctx.maybe_fail("lookup_order")
        order = get_order(ctx.db, ctx.customer["id"], order_id)
        if order is None:
            return json.dumps({"error": f"No order {order_id} found for this customer."})
        return json.dumps(order.as_dict())

    return lookup_order

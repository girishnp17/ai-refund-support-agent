"""Tool: lookup_customer — return the logged-in customer's profile."""
from __future__ import annotations

import json

from langchain_core.tools import tool

from tools.context import RunContext


def build(ctx: RunContext):
    @tool
    def lookup_customer() -> str:
        """Look up the current logged-in customer's profile: name, email, and fraud flag."""
        return json.dumps(ctx.customer)

    return lookup_customer

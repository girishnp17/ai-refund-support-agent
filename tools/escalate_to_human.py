"""Tool: escalate_to_human — hand the case to a human specialist."""
from __future__ import annotations

import json

from langchain_core.tools import tool

from tools.context import RunContext


def escalate_logic(reason: str) -> dict:
    return {
        "ok": True,
        "escalated": True,
        "message": "This case has been escalated to a human support specialist.",
        "reason": reason,
    }


def build(ctx: RunContext):
    @tool
    def escalate_to_human(reason: str) -> str:
        """Escalate to a human agent. Use when policy returns ESCALATE (fraud, > $500,
        defective) or when you cannot resolve the request."""
        ctx.outcome = "ESCALATED"
        return json.dumps(escalate_logic(reason))

    return escalate_to_human

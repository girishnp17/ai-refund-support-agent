"""Voice prompt = the ONE shared system prompt with spoken-delivery rules appended.

Single source of truth lives in `agent/prompt.py`; this just selects voice mode so the
voice and text front-ends can never drift apart.
"""
from __future__ import annotations

from agent.prompt import build_system_prompt


def build_voice_prompt(name: str, customer_id: str, orders: list[dict]) -> str:
    return build_system_prompt(name, customer_id, orders, voice=True)

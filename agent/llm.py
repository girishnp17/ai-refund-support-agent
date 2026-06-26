"""LLM factory — Groq via the dedicated ChatGroq integration.

ChatGroq does proper JSON tool-calling (the OpenAI-compat shim + Llama/gpt-oss-20b
emit malformed tool calls). Default model is openai/gpt-oss-120b (set via .env).
"""
from __future__ import annotations

from langchain_groq import ChatGroq

from config import LLM_API_KEY, LLM_MODEL


def build_llm() -> ChatGroq:
    """Construct the chat model (temperature 0 for consistent, defensible decisions)."""
    return ChatGroq(
        model=LLM_MODEL,
        api_key=LLM_API_KEY,
        temperature=0,
        timeout=30,
        max_retries=2,
    )

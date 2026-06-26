"""Central configuration, loaded from environment / .env."""
from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/refunds"
)

LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b").strip()

SIMULATE_TOOL_FAILURE = os.getenv("SIMULATE_TOOL_FAILURE", "0") == "1"

# LiveKit (browser voice). The agent worker uses LIVEKIT_URL; the browser uses
# LIVEKIT_PUBLIC_URL (defaults to the same — differs in Docker where the browser
# reaches the host while the worker reaches the `livekit` service).
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")
LIVEKIT_PUBLIC_URL = os.getenv("LIVEKIT_PUBLIC_URL", "") or LIVEKIT_URL
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")
VOICE_CUSTOMER_ID = os.getenv("VOICE_CUSTOMER_ID", "CUST-001")

# Policy constants (single source of numeric truth, mirrored in policy/policy.md).
REFUND_WINDOW_DAYS = 30
HUMAN_APPROVAL_THRESHOLD = 500.0

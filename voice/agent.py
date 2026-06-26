"""Voice front-end for the refund agent (bonus).

Same brain, different I/O: LiveKit handles speech (Cartesia STT/TTS + Silero VAD)
and hands the conversation to the SAME LangGraph agent via LiveKit's LangChain
`LLMAdapter`. The agent's tools, deterministic policy engine, and "hold the line"
guardrails are reused unchanged — no duplicated tools.

    speech in → Cartesia STT (ink-2) → [LangGraph agent · Groq gpt-oss-120b: tools + policy]
              → Cartesia TTS (sonic-3) → speech out

Run locally (mic in your terminal, no frontend / no LiveKit server):
    python -m voice.agent console

Requires: GROQ key (LLM_API_KEY, already used by the text agent) + CARTESIA_API_KEY.
Pick which customer you're "calling as" with VOICE_CUSTOMER_ID (default CUST-001).
"""
from __future__ import annotations

import asyncio
import logging
import os

from dotenv import load_dotenv
from livekit.agents import Agent, AgentSession, JobContext, WorkerOptions, cli
from livekit.plugins import cartesia, silero
from livekit.plugins.langchain import LLMAdapter

from agent.graph import build_voice_graph
from db.database import SessionLocal
from db.models import Customer
from tools._helpers import order_brief
from voice.prompt import build_voice_prompt

load_dotenv()
logger = logging.getLogger("refund-voice")

VOICE_CUSTOMER_ID = os.getenv("VOICE_CUSTOMER_ID", "CUST-001")
CARTESIA_VOICE = os.getenv("CARTESIA_VOICE", "").strip()

# ---- Voice pipeline models (named explicitly so the stack is self-documenting) ----
#   speech-to-text : Cartesia "ink-2"      (English; use "ink-whisper" for multilingual)
#   LLM (the brain): Groq "openai/gpt-oss-120b"  (set in config.py / .env, shared with chat)
#   text-to-speech : Cartesia "sonic-3"
STT_MODEL = os.getenv("CARTESIA_STT_MODEL", "ink-2")
TTS_MODEL = os.getenv("CARTESIA_TTS_MODEL", "sonic-3")


async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect()

    db = SessionLocal()

    # Who are we serving? In the browser, the token sets the participant identity to
    # the chosen customer id; read it. In console mode there's no such participant, so
    # fall back to VOICE_CUSTOMER_ID.
    customer_id = VOICE_CUSTOMER_ID
    try:
        participant = await asyncio.wait_for(ctx.wait_for_participant(), timeout=3.0)
        if participant and db.get(Customer, participant.identity) is not None:
            customer_id = participant.identity
    except Exception:
        pass

    customer = db.get(Customer, customer_id) or db.get(Customer, VOICE_CUSTOMER_ID)
    if customer is None:
        raise RuntimeError(
            f"Customer {customer_id} not found — run `python -m db.seed` first."
        )
    cust = {
        "id": customer.id, "name": customer.name,
        "email": customer.email, "fraud_flagged": customer.fraud_flagged,
    }
    instructions = build_voice_prompt(cust["name"], cust["id"], order_brief(customer.orders))

    # The SAME refund graph (tools + deterministic policy), bound to this customer.
    # ponytail: one DB session for the call's lifetime — fine at demo scale.
    graph, _run_ctx = build_voice_graph(db, cust)

    # stream_mode="custom" → only the graph's final answer (emitted via
    # get_stream_writer) is spoken; intermediate reasoning is not read aloud.
    agent = Agent(instructions=instructions, llm=LLMAdapter(graph=graph, stream_mode="custom"))

    tts = (
        cartesia.TTS(model=TTS_MODEL, voice=CARTESIA_VOICE)
        if CARTESIA_VOICE
        else cartesia.TTS(model=TTS_MODEL)
    )
    session = AgentSession(
        stt=cartesia.STT(model=STT_MODEL),   # Cartesia ink-2 — self-detects end of turn
        tts=tts,                              # Cartesia sonic-3
        vad=silero.VAD.load(),
        turn_detection="stt",
    )

    await session.start(agent=agent, room=ctx.room)
    await session.say(
        f"Hi {cust['name']}, thanks for calling support. How can I help with your refund today?"
    )


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))

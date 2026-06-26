"""FastAPI app: customer chat + admin reasoning dashboard.

- POST /api/chat            run one agent turn (LangGraph), persist trace, return outcome
- GET  /api/stream/{sid}    SSE — live reasoning trace steps for a session
- GET  /api/customers       persona switcher data
- GET  /api/sessions        recent sessions (admin list)
- GET  /api/sessions/{sid}  full trace for one session
- GET  /  and  /admin       the two UIs
"""
from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.graph import AgentRunner
from config import (
    LIVEKIT_API_KEY,
    LIVEKIT_API_SECRET,
    LIVEKIT_PUBLIC_URL,
    LLM_MODEL,
    SIMULATE_TOOL_FAILURE,
    VOICE_CUSTOMER_ID,
)
from db.database import get_session, init_db
from db.models import Customer, Session, TraceStep

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="AI Customer Support Agent")


@app.on_event("startup")
def _startup() -> None:
    init_db()


# ----------------------------- request models --------------------------------
class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    customer_id: str
    messages: list[Message]
    session_id: str | None = None


# ----------------------------- API: config -----------------------------------
@app.get("/api/config")
def get_config() -> dict:
    return {
        "model": LLM_MODEL,
        "simulate_tool_failure": SIMULATE_TOOL_FAILURE,
    }


@app.get("/api/customers")
def list_customers() -> list[dict]:
    with get_session() as db:
        out = []
        for c in db.query(Customer).order_by(Customer.id).all():
            out.append({
                "id": c.id, "name": c.name, "email": c.email,
                "fraud_flagged": c.fraud_flagged,
                "orders": [o.as_dict() for o in c.orders],
            })
        return out


@app.get("/api/policy")
def get_policy() -> dict:
    """Return the canonical refund policy document (the source of truth the agent reads)."""
    policy_path = Path(__file__).resolve().parent.parent / "policy" / "policy.md"
    return {"markdown": policy_path.read_text(encoding="utf-8")}


@app.get("/api/voice/token")
def voice_token(customer_id: str = VOICE_CUSTOMER_ID) -> dict:
    """Mint a LiveKit access token so the browser can join a voice room.

    The participant identity is the customer_id, which the voice agent reads to
    decide who it's serving. A fresh room per request → automatic agent dispatch.
    """
    from livekit import api as lk_api

    with get_session() as db:
        if db.get(Customer, customer_id) is None:
            raise HTTPException(404, f"Customer {customer_id} not found")

    room = f"refund-{uuid.uuid4().hex[:8]}"
    token = (
        lk_api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET)
        .with_identity(customer_id)
        .with_name(customer_id)
        .with_grants(lk_api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )
    return {"url": LIVEKIT_PUBLIC_URL, "token": token, "room": room, "identity": customer_id}


# ----------------------------- API: chat -------------------------------------
def _run_chat(req: ChatRequest) -> dict:
    with get_session() as db:
        customer = db.get(Customer, req.customer_id)
        if customer is None:
            raise HTTPException(404, f"Customer {req.customer_id} not found")

        session = db.get(Session, req.session_id) if req.session_id else None
        if session is None:
            sid = req.session_id or f"sess-{uuid.uuid4().hex[:10]}"
            session = Session(id=sid, customer_id=customer.id)
            db.add(session)
            db.flush()
        else:
            session.customer_id = customer.id

        runner = AgentRunner(db, session, customer)
        return runner.run([m.model_dump() for m in req.messages])


@app.post("/api/chat")
async def chat(req: ChatRequest) -> dict:
    # Agent run is sync (LLM + DB) -> offload so SSE pollers stay responsive.
    return await run_in_threadpool(_run_chat, req)


# ----------------------------- API: trace stream -----------------------------
def _fetch_steps(session_id: str, after_idx: int) -> list[dict]:
    with get_session() as db:
        rows = (
            db.query(TraceStep)
            .filter(TraceStep.session_id == session_id, TraceStep.idx > after_idx)
            .order_by(TraceStep.idx)
            .all()
        )
        return [r.as_dict() for r in rows]


@app.get("/api/stream/{session_id}")
async def stream(session_id: str) -> StreamingResponse:
    """Server-Sent Events: emit new trace steps as the agent produces them."""

    async def event_gen():
        last_idx = -1
        idle_ticks = 0
        # tell the client we're connected
        yield "event: ready\ndata: {}\n\n"
        while idle_ticks < 1200:  # ~5 min safety cap
            steps = await run_in_threadpool(_fetch_steps, session_id, last_idx)
            if steps:
                idle_ticks = 0
                for s in steps:
                    last_idx = s["idx"]
                    yield f"data: {json.dumps(s)}\n\n"
                    if s["type"] == "decision":
                        yield "event: turn_done\ndata: {}\n\n"
            else:
                idle_ticks += 1
            await asyncio.sleep(0.25)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ----------------------------- API: sessions (admin) -------------------------
@app.get("/api/sessions")
def list_sessions() -> list[dict]:
    with get_session() as db:
        rows = db.query(Session).order_by(Session.created_at.desc()).limit(50).all()
        return [{
            "id": s.id, "customer_id": s.customer_id,
            "created_at": s.created_at.isoformat() if s.created_at else None,
            "final_decision": s.final_decision,
            "final_message": s.final_message,
        } for s in rows]


@app.get("/api/sessions/{session_id}")
def get_session_detail(session_id: str) -> dict:
    with get_session() as db:
        s = db.get(Session, session_id)
        if s is None:
            raise HTTPException(404, "session not found")
        steps = (db.query(TraceStep).filter(TraceStep.session_id == session_id)
                 .order_by(TraceStep.idx).all())
        return {
            "id": s.id, "customer_id": s.customer_id,
            "final_decision": s.final_decision, "final_message": s.final_message,
            "steps": [st.as_dict() for st in steps],
        }


# ----------------------------- UI --------------------------------------------
@app.get("/")
def chat_ui() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/admin")
def admin_ui() -> FileResponse:
    return FileResponse(WEB_DIR / "admin.html")


@app.get("/voice")
def voice_ui() -> FileResponse:
    return FileResponse(WEB_DIR / "voice.html")


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

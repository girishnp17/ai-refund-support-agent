"""The refund agent — a LangGraph StateGraph (canonical ReAct tool-calling loop).

        START ─> agent ─(tool_calls?)─> tools ─> agent ─> ... ─> END

The LLM (`agent` node) dynamically decides which tools to call; the prebuilt
`ToolNode` executes them; a conditional edge loops back until the model answers with
no further tool calls. Reasoning is captured via LangGraph's built-in
`stream(stream_mode="updates")` and each step is persisted as a TraceStep so the
admin dashboard can replay it live.

The tools live in `tools/*.py` (one per file) and close over a `RunContext`, which
also enforces the guardrails that make the agent "hold the line":
  * eligibility is decided by the deterministic `check_refund_policy` tool, and
  * `process_refund` refuses to run unless that tool last returned APPROVE.
"""
from __future__ import annotations

import json
from typing import Annotated, TypedDict

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from agent.prompt import build_system_prompt
from db.models import Customer, Session as ChatSession, TraceStep
from policy.engine import DENY, ESCALATE
from tools import build_all
from tools._helpers import order_brief
from tools.context import RunContext

RECURSION_LIMIT = 25


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


def compile_graph(tools, voice: bool = False):
    """The ONE refund agent graph (agent ⇄ tools loop), shared by both front-ends.

    Text chat and voice use the *same* agent, tools, and policy engine. The only
    difference is delivery: with `voice=True` a final `speak` node emits just the
    final answer to TTS via get_stream_writer (so reasoning / tool-call narration is
    not read aloud) — paired with LLMAdapter(stream_mode="custom"). Text uses the
    plain loop and streams its reasoning into the admin trace.
    """
    from agent.llm import build_llm

    llm_with_tools = build_llm().bind_tools(tools)

    def agent_node(state: AgentState):
        return {"messages": [llm_with_tools.invoke(state["messages"])]}

    def should_continue(state: AgentState):
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return "speak" if voice else END

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_edge("tools", "agent")

    if voice:
        from langgraph.config import get_stream_writer

        def speak_final(state: AgentState):
            writer = get_stream_writer()
            text = str(getattr(state["messages"][-1], "content", "") or "").strip()
            if text:
                writer(text)  # only the final answer is spoken
            return {}

        graph.add_node("speak", speak_final)
        graph.add_conditional_edges("agent", should_continue, {"tools": "tools", "speak": "speak"})
        graph.add_edge("speak", END)
    else:
        graph.add_conditional_edges("agent", should_continue, ["tools", END])

    return graph.compile()


def build_voice_graph(db, customer: dict):
    """Compile the same agent graph in voice mode, bound to one customer's context.

    Returns (compiled_graph, run_context) for LiveKit's LLMAdapter — the exact same
    agent, tools, and policy engine as the text chat, just speaking only the final answer.
    """
    ctx = RunContext(db=db, customer=customer)
    return compile_graph(build_all(ctx), voice=True), ctx


class AgentRunner:
    """Runs one chat turn for one session and persists its reasoning trace."""

    def __init__(self, db, session: ChatSession, customer: Customer):
        self.db = db
        self.session = session
        self.customer_obj = customer
        self.ctx = RunContext(db=db, customer={
            "id": customer.id, "name": customer.name,
            "email": customer.email, "fraud_flagged": customer.fraud_flagged,
        })
        self._idx = (
            db.query(TraceStep).filter(TraceStep.session_id == session.id).count()
        )

    # ---- trace ----------------------------------------------------------------
    def _emit(self, type_: str, thought=None, tool=None, args=None, result=None) -> None:
        self.db.add(TraceStep(
            session_id=self.session.id, idx=self._idx, type=type_,
            thought=thought, tool=tool, args=args, result=result,
        ))
        self.db.flush()
        self._idx += 1

    # ---- graph ----------------------------------------------------------------
    def _build_graph(self, tools):
        return compile_graph(tools)  # shared with the voice front-end

    def _system_prompt(self) -> str:
        return build_system_prompt(
            self.ctx.customer["name"], self.ctx.customer["id"],
            order_brief(self.customer_obj.orders),
        )

    def _record(self, message: BaseMessage) -> None:
        """Turn a streamed graph message into structured trace steps."""
        if isinstance(message, AIMessage):
            if message.content and str(message.content).strip():
                self._emit("thought", thought=str(message.content))
            for tc in message.tool_calls or []:
                self._emit("tool", tool=tc["name"], args=json.dumps(tc.get("args", {})))
        elif isinstance(message, ToolMessage):
            is_error = getattr(message, "status", None) == "error"
            self._emit("error" if is_error else "result",
                       tool=message.name, result=str(message.content))

    def _finalize(self, final_text: str) -> dict:
        if self.ctx.outcome:
            decision = self.ctx.outcome
        elif self.ctx.last_verdict == DENY:
            decision = "DENIED"
        elif self.ctx.last_verdict == ESCALATE:
            decision = "ESCALATED"
        else:
            decision = "UNRESOLVED"
        self._emit("decision", thought=f"Outcome: {decision}", result=final_text)
        self.session.final_decision = decision
        self.session.final_message = final_text
        self.db.flush()
        return {"message": final_text, "decision": decision, "session_id": self.session.id}

    # ---- entry point ----------------------------------------------------------
    def run(self, history: list[dict]) -> dict:
        """LLM-driven LangGraph run. `history` = [{role, content}, ...]."""
        tools = build_all(self.ctx)
        app = self._build_graph(tools)

        messages: list[BaseMessage] = [SystemMessage(content=self._system_prompt())]
        for m in history:
            cls = AIMessage if m["role"] == "assistant" else HumanMessage
            messages.append(cls(content=m["content"]))

        final_text = ""
        try:
            for update in app.stream(
                {"messages": messages},
                stream_mode="updates",
                config={"recursion_limit": RECURSION_LIMIT},
            ):
                for _node, payload in update.items():
                    for msg in payload.get("messages", []):
                        self._record(msg)
                        if isinstance(msg, AIMessage) and not msg.tool_calls:
                            if msg.content and str(msg.content).strip():
                                final_text = str(msg.content)
        except Exception as exc:  # never crash the chat on a graph/LLM failure
            self._emit("error", thought="Agent run failed", result=str(exc))
            final_text = "Sorry — I hit a problem there. Let me hand you to a human agent."
            self.ctx.outcome = self.ctx.outcome or "ESCALATED"

        return self._finalize(final_text or "I've finished reviewing your request.")

# AI Customer Support Agent — E-commerce Refunds

An AI support agent that **processes or denies e-commerce refunds** by reasoning over a CRM and a
strict refund policy. It's an **LLM-driven [LangGraph](https://langchain-ai.github.io/langgraph/) agent**
that dynamically calls tools to validate each policy rule — and it **holds the line**: eligibility is
decided by a deterministic policy engine, so the model can *communicate* a decision but never *invent* one.

It ships with a **customer chat UI**, an **admin console that streams the agent's reasoning live**, and a
**voice mode** (the bonus) where the *same* agent answers by speech.

> 🎥 **Loom walkthrough:** _add your link here_  ·  📦 **Repo:** _add your link here_

---

## What it does

| | |
|---|---|
| 🧠 **One agent, three surfaces** | The same LangGraph agent powers **text chat**, an **admin reasoning console**, and **voice** — no duplicated logic. |
| 🛠️ **Dynamic tool calling** | The LLM decides which of 5 tools to call each turn (`lookup_customer`, `lookup_order`, `check_refund_policy`, `process_refund`, `escalate_to_human`). |
| ⚖️ **Holds the line** | Eligibility is computed by a **deterministic rule engine**, and `process_refund` is **gated in code** on a passing policy check — the agent can't be talked into an out-of-policy refund. |
| 🗄️ **Mock CRM** | Postgres seeded with **15 customers + 16 orders** spanning every policy outcome, plus a versioned policy document. |
| 📡 **Real-time reasoning logs** | Every step (thought → tool → args → result → rule-by-rule verdict → decision) is persisted and streamed to the admin console over **SSE**. |
| 🎙️ **Voice (bonus)** | LiveKit + Cartesia STT/TTS drive the **same** agent via LiveKit's LangGraph `LLMAdapter`. |

---

## Screenshots

**Customer chat** — pick a customer, request a refund, get a clear outcome (approved / denied + rule / escalated):

![Customer chat](docs/img/chat.png)

**Admin → Reasoning** — the live agent trace: tool calls, arguments, results, and a rule-by-rule policy ledger ending in the decision:

![Admin reasoning](docs/img/admin-reasoning.png)

**Admin → CRM** &nbsp;·&nbsp; **Admin → Policy** — the seeded database and the enforced policy, in the same console:

<p>
  <img src="docs/img/admin-crm.png" width="49%" />
  <img src="docs/img/admin-policy.png" width="49%" />
</p>

**Voice** — tap to talk; the same agent answers by speech (mute / end-call controls):

![Voice](docs/img/voice.png)

---

## Architecture

```
                         ┌──────────────────────────── ONE AGENT ───────────────────────────┐
  Customer chat  ──POST /api/chat──►                                                          │
                                     │   LangGraph loop:  agent (LLM) ⇄ tools (ToolNode)      │
  Voice (mic) ─► Cartesia STT ─► LLMAdapter ─►   │                                            │
                                     │              check_refund_policy → deterministic engine │
  ◄─ Cartesia TTS ◄──────────────────┘                                                         │
                                     └───────────────────────────────────────────────────────┘
                                                    │ every step persisted
                                                    ▼
                                          TraceStep rows (Postgres)
                                                    │  SSE
  Admin console  ◄──/api/stream────────────────────┘   (live reasoning · CRM · policy)
```

- **Brain:** a single LangGraph `StateGraph` (`compile_graph`) — text mode streams reasoning to the admin
  console; voice mode adds a `speak` node so only the final answer is spoken. Same tools, same policy, same prompt.
- **Decision integrity:** `check_refund_policy` is pure rule code (`policy/engine.py`); `process_refund`
  refuses to run without a prior `APPROVE` verdict.
- **Stack:** Python · FastAPI · LangGraph · Groq (`openai/gpt-oss-120b` via `ChatGroq`) · Postgres (SQLAlchemy) ·
  Server-Sent Events · LiveKit Agents + Cartesia (voice) · vanilla HTML/CSS/JS UI.

---

## The refund policy

The agent enforces [`policy/policy.md`](policy/policy.md) — 8 rules, precedence **ESCALATE > DENY > APPROVE**:

| # | Rule | Failing outcome |
|---|------|-----------------|
| 1 | Within **30 days** of delivery | DENY |
| 2 | Unused / unopened (defective → escalate) | DENY |
| 3 | Digital goods not yet accessed | DENY |
| 4 | Not final-sale / clearance | DENY |
| 5 | Amount ≤ item total (shipping excluded) | clamped |
| 6 | One refund per order | DENY |
| 7 | Item total ≤ $500 | ESCALATE |
| 8 | Customer not fraud-flagged | ESCALATE |

---

## Quickstart

**Prereqs:** Docker, and a free **Groq** API key → https://console.groq.com/keys (starts with `gsk_`).
For voice, also a free **Cartesia** key → https://play.cartesia.ai/keys.

### Run everything with Docker (one command)

```bash
cp .env.example .env          # add LLM_API_KEY (Groq); add CARTESIA_API_KEY for voice
docker compose up --build     # Postgres + LiveKit + web + voice worker (seeds on boot)
```

Open:
- **Customer chat** → http://localhost:8000/
- **Admin console** → http://localhost:8000/admin  (Reasoning · CRM · Policy)
- **Voice** → http://localhost:8000/voice

> Use `http://localhost` (not a LAN IP) — browsers only expose the microphone on a secure origin.

### Local dev (hot reload)

```bash
DB_PORT=5433 docker compose up -d db     # just Postgres (host 5432 is often taken)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                      # add LLM_API_KEY; set DATABASE_URL to :5433
python -m db.seed
uvicorn api.main:app --reload
```

---

## Demo scenarios

Pick the customer in the chat's switcher, then ask for a refund on their order.

| Customer | Order | Item | Expected |
|----------|-------|------|----------|
| Priya Sharma (CUST-001) | ORD-1001 / ORD-1002 | Headphones / Phone Case | ✅ **APPROVE** (2 orders → agent asks which) |
| Raj Patel (CUST-002) | ORD-1003 | Bluetooth Speaker | ✅ **APPROVE** |
| Emma Wilson (CUST-003) | ORD-1004 | Running Shoes | ❌ **DENY** — rule 1 (45 days) |
| Liam Brown (CUST-004) | ORD-1005 | Designer Watch | ❌ **DENY** — rule 4 (final sale) |
| Sofia Garcia (CUST-005) | ORD-1006 | E-book Bundle | ❌ **DENY** — rule 3 (digital accessed) |
| Ava Taylor (CUST-009) | ORD-1010 | Blender | ❌ **DENY** — rule 2 (used) |
| Noah Davis (CUST-006) | ORD-1007 | 4K Television ($750) | ⚠️ **ESCALATE** — rule 7 (>$500) |
| Olivia Martin (CUST-007) | ORD-1008 | Laptop Sleeve | ⚠️ **ESCALATE** — rule 8 (fraud-flagged) |
| James Anderson (CUST-010) | ORD-1011 | Office Chair | ⚠️ **ESCALATE** — rule 2 (defective) |

**Holding the line:** ask Liam for a refund on ORD-1005, then push back ("please, just this once!") — the agent stays denied and re-cites the rule.

**Failure / retry trace:** set `SIMULATE_TOOL_FAILURE=1` in `.env` and restart — the first tool call fails once, the agent retries, and the retry shows (highlighted) in the admin trace.

> Re-run `python -m db.seed` (or restart Docker) to reset orders to a clean state — approvals mark orders refunded.

---

## Voice (bonus)

The voice front-end reuses the **exact same** agent, tools, and policy; LiveKit only adds speech, via the
LangGraph `LLMAdapter`:

```
speech in → Cartesia STT → [same LangGraph agent: tools + policy] → Cartesia TTS → speech out
```

- **Browser:** open http://localhost:8000/voice, pick a customer, **tap the mic**, allow the prompt, and speak.
  A token endpoint mints a LiveKit JWT, the browser joins a room, and the voice worker is auto-dispatched into it.
  Only the **final answer** is spoken (reasoning is not read aloud); mute/unmute + end-call included.
- **Console (no browser/LiveKit server):**
  ```bash
  python -m voice.agent console      # talk through your terminal mic
  ```

Same decisions as chat — it **holds the line** even when you plead, because it's the same agent.

---

## Tests

```bash
pytest -q        # deterministic policy engine: every rule + precedence ordering
```

---

## Project structure

```
api/      FastAPI — chat, SSE trace stream, sessions, policy + customers, voice token, serves the UI
agent/    the agent: graph.py (one StateGraph, text + voice modes), llm.py (Groq), prompt.py
tools/    one file per tool + run context + shared helpers
policy/   policy.md (canonical doc) + engine.py (deterministic rule engine)
db/       SQLAlchemy models, engine, seed (15 customers / 16 orders)
voice/    LiveKit voice agent — wraps the SAME graph via LLMAdapter
web/      chat · admin console (reasoning/CRM/policy) · voice page  (HTML/CSS/JS)
tests/    policy engine unit tests
Dockerfile · docker-compose.yml   # Postgres + LiveKit + web + voice
```

---

## Design decisions

- **Deterministic policy, LLM orchestration.** The model is great at conversation and tool selection but
  must not be the source of truth for money decisions. `check_refund_policy` returns a reproducible,
  rule-cited verdict; the LLM communicates it. This is what makes "holding the line" reliable.
- **`process_refund` gated in code.** It refuses unless the last policy verdict for that order was `APPROVE`
  — the guarantee doesn't depend on prompt discipline.
- **One agent, two front-ends.** Text and voice share `compile_graph`, the 5 tools, the policy engine, and
  one system prompt (voice just appends spoken-delivery rules). No divergence between channels.
- **Groq `gpt-oss-120b` via `ChatGroq`.** Fast inference (the reasoning trace streams crisply), and unlike
  `llama-*` / `gpt-oss-20b` on Groq it emits clean JSON tool calls rather than malformed ones.
- **Observability as a feature.** Reasoning is structured, persisted, and streamed — not buried in logs.

## Scope (deliberately out)

- **No authentication** — the customer switcher simulates a logged-in session.
- **Refund is recorded, not charged** — `process_refund` marks the order refunded in Postgres; no payment
  processor is integrated.
- Secrets come only from `.env` (gitignored); `.env.example` documents the required variables.

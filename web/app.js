// Customer chat UI: persona switcher + multi-turn chat + live "thinking" via SSE.
const $ = (id) => document.getElementById(id);
const thread = $("thread"), statusEl = $("status"), statusText = $("statusText");

let customers = [];
let current = null;       // current customer object
let sessionId = null;     // per-customer chat session
let history = [];         // [{role, content}]
let es = null;            // EventSource for live trace
let sending = false;

const newSessionId = () => "sess-" + Math.random().toString(36).slice(2, 12);

async function boot() {
  const cfg = await fetch("/api/config").then((r) => r.json());
  $("modelBadge").textContent = "Model: " + cfg.model;

  customers = await fetch("/api/customers").then((r) => r.json());
  const sel = $("customerSelect");
  sel.innerHTML = customers
    .map((c) => `<option value="${c.id}">${c.name} — ${c.id}</option>`)
    .join("");
  sel.addEventListener("change", () => selectCustomer(sel.value));
  selectCustomer(customers[0].id);
}

function selectCustomer(id) {
  current = customers.find((c) => c.id === id);
  sessionId = newSessionId();
  history = [];
  renderPersona();
  thread.innerHTML = "";
  addEmpty();
}

function renderPersona() {
  const c = current;
  const flag = c.fraud_flagged ? `<span class="flag">⚠ fraud-flagged</span>` : "";
  const orders = c.orders
    .map(
      (o) => `<div class="order-row ${o.status === "refunded" ? "refunded" : ""}">
        <span class="oid">${o.id}</span>
        <span class="ometa">${o.item}<br><span class="amt">$${o.total.toFixed(2)}</span></span>
      </div>`
    )
    .join("");
  $("personaCard").innerHTML = `
    <div class="name">${c.name}</div>
    <div class="email">${c.email}</div>
    ${flag}
    <div class="orders">${orders}</div>`;
}

function addEmpty() {
  const d = document.createElement("div");
  d.className = "empty";
  d.innerHTML = `You're chatting as <strong>${escapeHtml(current.name)}</strong>. Try a quick request:`;

  // Customer-aware suggestion chips — click to send (great for a no-typing demo).
  const chips = document.createElement("div");
  chips.className = "suggestions";
  const queries = [];
  // Natural-language query first: the agent must infer which order from the item name.
  if (current.orders[0]) {
    queries.push(`My ${current.orders[0].item.toLowerCase()} broke, I want my money back`);
  }
  current.orders.slice(0, 2).forEach((o) => queries.push(`I'd like a refund for ${o.id}`));
  if (current.orders.length > 1) queries.push("I want a refund");
  queries.forEach((q) => {
    const b = document.createElement("button");
    b.className = "chip-btn";
    b.textContent = q;
    b.addEventListener("click", () => send(q));
    chips.appendChild(b);
  });
  d.appendChild(chips);
  thread.appendChild(d);
}

function addMessage(role, content, decision) {
  const empty = thread.querySelector(".empty");
  if (empty) empty.remove();
  const d = document.createElement("div");
  d.className = "msg " + role;
  const who = role === "user" ? current.name : "Aria";
  let html = `<div class="who">${who}</div>${fmt(content)}`;
  if (decision) html += `<div class="decision d-${decision}">${decision}</div>`;
  d.innerHTML = html;
  thread.appendChild(d);
  thread.scrollTop = thread.scrollHeight;
}

const escapeHtml = (s) =>
  s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

// minimal markdown: **bold** -> <strong>, keep line breaks
const fmt = (s) =>
  escapeHtml(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");

function openTrace() {
  if (es) es.close();
  es = new EventSource(`/api/stream/${sessionId}`);
  es.onmessage = (e) => {
    try {
      const step = JSON.parse(e.data);
      const label =
        step.type === "tool" ? `Calling ${step.tool}…`
        : step.type === "result" ? `Got result from ${step.tool}`
        : step.type === "error" ? `Tool error — retrying…`
        : step.type === "decision" ? `Finalizing…`
        : "Thinking…";
      showStatus(label);
    } catch {}
  };
  es.addEventListener("turn_done", () => closeTrace());
}
function closeTrace() { if (es) { es.close(); es = null; } hideStatus(); }
function showStatus(t) { statusText.textContent = t; statusEl.hidden = false; }
function hideStatus() { statusEl.hidden = true; }

async function send(text) {
  if (sending) return;
  sending = true;
  $("input").value = "";
  addMessage("user", text);
  history.push({ role: "user", content: text });
  showStatus("Thinking…");
  openTrace();

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_id: current.id, messages: history, session_id: sessionId }),
    });
    const data = await res.json();
    addMessage("assistant", data.message, data.decision);
    history.push({ role: "assistant", content: data.message });
  } catch (err) {
    addMessage("assistant", "Something went wrong. Please try again.");
  } finally {
    closeTrace();
    sending = false;
  }
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("input").value.trim();
  if (text) send(text);
});

boot();

// Refund Ops Console — Reasoning timeline + CRM table + Policy doc.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
const colorKeywords = (s) =>
  s.replace(/\bAPPROVE\b/g, '<span class="verdict-APPROVE">APPROVE</span>')
   .replace(/\bDENY\b/g, '<span class="verdict-DENY">DENY</span>')
   .replace(/\bESCALATE\b/g, '<span class="verdict-ESCALATE">ESCALATE</span>');

let selected = null, es = null, renderedIdx = -1;
let crmLoaded = false, policyLoaded = false;

async function boot() {
  const cfg = await fetch("/api/config").then((r) => r.json());
  $("modelBadge").textContent = cfg.model;

  document.querySelectorAll(".tab").forEach((t) =>
    t.addEventListener("click", () => switchView(t.dataset.view))
  );

  refreshSessions();
  setInterval(() => { if (currentView() === "reasoning") refreshSessions(); }, 2000);
}

const currentView = () => document.querySelector(".view.active").id.replace("view-", "");

function switchView(view) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === view));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + view));
  if (view === "crm" && !crmLoaded) loadCRM();
  if (view === "policy" && !policyLoaded) loadPolicy();
}

/* ---------------- Reasoning ---------------- */
async function refreshSessions() {
  const sessions = await fetch("/api/sessions").then((r) => r.json());
  $("sessionList").innerHTML = sessions
    .map((s) => `<div class="session-item ${s.id === selected ? "active" : ""}" data-id="${s.id}">
        <div class="sid">${s.id}</div>
        <div class="meta">${s.customer_id || ""}</div>
        <span class="sdec d-${s.final_decision || "UNRESOLVED"}">${s.final_decision || "running…"}</span>
      </div>`)
    .join("");
  $("sessionList").querySelectorAll(".session-item").forEach((el) =>
    el.addEventListener("click", () => select(el.dataset.id))
  );
  if ($("followLatest").checked && sessions.length && sessions[0].id !== selected) {
    select(sessions[0].id);
  }
}

async function select(id) {
  if (id === selected) return;
  selected = id; renderedIdx = -1;
  $("traceTitle").textContent = id;
  $("trace").innerHTML = '<div class="timeline" id="timeline"></div>';
  refreshSessions();

  const detail = await fetch(`/api/sessions/${id}`).then((r) => r.json());
  detail.steps.forEach(renderStep);

  if (es) es.close();
  es = new EventSource(`/api/stream/${id}`);
  $("liveBadge").hidden = false;
  es.onmessage = (e) => { try { renderStep(JSON.parse(e.data)); } catch {} };
}

function renderStep(step) {
  if (step.idx <= renderedIdx) return;
  renderedIdx = step.idx;
  const tl = $("timeline");
  tl.querySelectorAll(".live-node").forEach((n) => n.classList.remove("live-node"));

  const el = document.createElement("div");
  el.className = "step " + step.type + " live-node";

  let head = `<div class="step-head"><span class="tag">${step.type}</span>`;
  if (step.tool) head += `<span class="step-tool">${step.tool}()</span>`;
  head += `</div>`;

  let body = "";
  if (step.thought) body += `<div class="body-text">${esc(step.thought)}</div>`;
  if (step.args) body += `<div class="kv"><span class="k">args</span> ${esc(step.args)}</div>`;
  if (step.result) body += renderResult(step);

  el.innerHTML = `<div class="step-card">${head}<div class="step-body">${body}</div></div>`;
  tl.appendChild(el);
  $("trace").scrollTop = $("trace").scrollHeight;
}

function renderResult(step) {
  if (step.tool === "check_refund_policy") {
    try {
      const v = JSON.parse(step.result);
      if (v.rules) {
        const rows = v.rules.map((r) =>
          `<div class="ledger-row ${r.passed ? "pass" : "fail"}">
             <span class="rnum">${r.rule_id}</span>
             <span class="rname">${esc(r.name)}<span style="color:var(--faint)"> — ${esc(r.detail)}</span></span>
             <span class="rmark">${r.passed ? "PASS" : "FAIL"}</span>
           </div>`).join("");
        return `<div class="ledger">${rows}</div>
          <div class="verdict-line verdict-${v.decision}">→ ${v.decision}${v.rule_id ? ` · rule ${v.rule_id}` : ""}</div>
          <div class="verdict-note">${esc(v.explanation || "")}</div>`;
      }
    } catch {}
  }
  return `<div class="kv">${esc(step.result)}</div>`;
}

/* ---------------- CRM ---------------- */
function daysAgo(iso) {
  if (!iso) return "—";
  const d = Math.floor((Date.now() - new Date(iso)) / 86400000);
  return d <= 0 ? "today" : `${d}d ago`;
}
function orderChips(o, fraud) {
  const c = [];
  if (fraud) c.push(`<span class="chip bad">fraud</span>`);
  if (o.is_final_sale) c.push(`<span class="chip warn">final sale</span>`);
  if (o.is_digital) c.push(`<span class="chip">${o.digital_accessed ? "digital · accessed" : "digital"}</span>`);
  if (o.is_used) c.push(`<span class="chip warn">used</span>`);
  if (o.is_defective) c.push(`<span class="chip bad">defective</span>`);
  if (o.total > 500) c.push(`<span class="chip warn">&gt;$500</span>`);
  if (!c.length) c.push(`<span class="chip ok">standard</span>`);
  return `<div class="chips">${c.join("")}</div>`;
}
async function loadCRM() {
  crmLoaded = true;
  const customers = await fetch("/api/customers").then((r) => r.json());
  const rows = [];
  for (const c of customers) {
    c.orders.forEach((o, i) => {
      rows.push(`<tr>
        <td class="crm-cust">${i === 0 ? `${esc(c.name)}<span class="cid">${c.id}${c.fraud_flagged ? " · ⚠ fraud" : ""}</span>` : ""}</td>
        <td class="mono" style="color:var(--agent-2)">${o.id}</td>
        <td>${esc(o.item)}<span class="sub">${esc(o.category)}</span></td>
        <td class="amt-cell">$${o.total.toFixed(2)}</td>
        <td class="mono" style="color:var(--muted)">${daysAgo(o.delivery_date)}</td>
        <td><span class="st-pill st-${o.status}">${o.status}</span></td>
        <td>${orderChips(o, c.fraud_flagged)}</td>
      </tr>`);
    });
  }
  $("crmBody").innerHTML = rows.join("");
}

/* ---------------- Policy ---------------- */
async function loadPolicy() {
  policyLoaded = true;
  const { markdown } = await fetch("/api/policy").then((r) => r.json());
  $("policyDoc").innerHTML = renderPolicy(markdown);
}
function renderPolicy(md) {
  // join wrapped lines within a paragraph/rule (single \n not before blank/#/-/>/number)
  md = md.replace(/\n(?!\s*\n|#|\s*-\s|>|\d+\.)/g, " ");
  const lines = md.split("\n");
  let html = "", inPrec = false, prec = [];
  for (let raw of lines) {
    const line = raw.trim();
    const rule = line.match(/^(\d+)\.\s+\*\*(.+?)\*\*\s*(.*)$/);
    if (rule) {
      const desc = colorKeywords(esc(rule[3]).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/→/g, "→"));
      html += `<div class="rule-card"><div class="rno">${rule[1]}</div>
        <div><div class="rtitle">${esc(rule[2].replace(/\.$/, ""))}</div>
        <div class="rdesc">${desc}</div></div></div>`;
      continue;
    }
    if (line.startsWith("## ")) { inPrec = line.toLowerCase().includes("precedence"); if (!inPrec) html += `<h2>${esc(line.slice(3))}</h2>`; continue; }
    if (line.startsWith("# ")) { html += `<h1>${esc(line.slice(2))}</h1>`; continue; }
    if (inPrec && line.startsWith("- ")) { prec.push(colorKeywords(esc(line.slice(2)).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"))); continue; }
    if (line && !line.startsWith("#") && !inPrec && !line.startsWith(">")) {
      html += `<p>${colorKeywords(esc(line).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>"))}</p>`;
    }
  }
  if (prec.length) html += `<div class="precedence"><b>Decision precedence</b><br>${prec.join("<br>")}</div>`;
  return html;
}

boot();

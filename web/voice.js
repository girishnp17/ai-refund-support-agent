// Browser voice: connect to a LiveKit room, publish mic, play the agent's audio.
// The voice worker (python -m voice.agent dev) is auto-dispatched to the room.
// (LiveKit SDK is loaded deferred; read window.LivekitClient at call time.)
const $ = (id) => document.getElementById(id);
const orb = $("orb"), statusEl = $("status"), transcript = $("transcript");
const muteBtn = $("muteBtn"), endBtn = $("endBtn"), sel = $("customerSelect");

let room = null;
let connecting = false;
let muted = false;

async function boot() {
  const cfg = await fetch("/api/config").then((r) => r.json());
  $("modelBadge").textContent = cfg.model;
  const customers = await fetch("/api/customers").then((r) => r.json());
  sel.innerHTML = customers
    .map((c) => `<option value="${c.id}">${c.name} — ${c.id}${c.fraud_flagged ? " ⚠" : ""}</option>`)
    .join("");
}

function setStatus(t) { statusEl.textContent = t; }

async function start() {
  if (connecting || room) return;
  const LK = window.LivekitClient;
  if (!LK) { setStatus("Voice SDK still loading — try again in a moment."); return; }

  // The microphone API only exists in a SECURE context (https or http://localhost).
  // On a LAN IP / hostname over http, navigator.mediaDevices is undefined.
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    setStatus(
      `🎤 Mic blocked — this page must be opened as http://localhost:${location.port || 8000}/voice ` +
      `(you're on "${location.host}", which isn't a secure context). Switch to localhost and reload.`
    );
    return;
  }
  // Ask for the mic up front so permission/device problems surface clearly.
  try {
    const probe = await navigator.mediaDevices.getUserMedia({ audio: true });
    probe.getTracks().forEach((t) => t.stop());
  } catch (e) {
    setStatus(`🎤 Microphone unavailable (${e.name}: ${e.message}). Allow it via the address-bar lock icon → Site settings → Microphone, check a mic is connected, then tap again.`);
    return;
  }

  connecting = true;
  setStatus("Connecting…");
  orb.classList.add("connecting");
  try {
    const data = await fetch(`/api/voice/token?customer_id=${encodeURIComponent(sel.value)}`)
      .then((r) => r.json());
    room = new LK.Room({ adaptiveStream: true, dynacast: true });

    room.on(LK.RoomEvent.TrackSubscribed, (track) => {
      if (track.kind === "audio") {
        const el = track.attach();
        el.autoplay = true;
        document.body.appendChild(el);
      }
    });
    room.on(LK.RoomEvent.TranscriptionReceived, (segments, participant) => {
      const who = participant && participant.identity === data.identity ? "you" : "aria";
      const text = segments.map((s) => s.text).join(" ");
      if (text.trim()) addLine(who, text);
    });
    room.on(LK.RoomEvent.Disconnected, () => teardown());
    room.on(LK.RoomEvent.ParticipantConnected, () => setStatus("Aria joined — say hello 👋"));

    await room.connect(data.url, data.token);
    await room.localParticipant.setMicrophoneEnabled(true);

    sel.disabled = true;
    orb.classList.remove("connecting");
    orb.classList.add("live");
    muteBtn.hidden = false; endBtn.hidden = false;
    setStatus("Listening… speak your refund request");
  } catch (err) {
    setStatus("Couldn't connect. Is the LiveKit server + voice worker running?");
    orb.classList.remove("connecting");
    room = null;
  } finally {
    connecting = false;
  }
}

function addLine(who, text) {
  const d = document.createElement("div");
  d.className = "t-line t-" + who;
  d.innerHTML = `<span class="t-who">${who === "you" ? "You" : "Aria"}</span>${escapeHtml(text)}`;
  transcript.appendChild(d);
  transcript.scrollTop = transcript.scrollHeight;
}
const escapeHtml = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

async function toggleMute() {
  if (!room) return;
  muted = !muted;
  await room.localParticipant.setMicrophoneEnabled(!muted);
  muteBtn.textContent = muted ? "Unmute" : "Mute";
  muteBtn.classList.toggle("muted", muted);
  orb.classList.toggle("muted", muted);
  setStatus(muted ? "Muted" : "Listening…");
}

async function end() {
  if (room) await room.disconnect();
  teardown();
}

function teardown() {
  room = null; muted = false;
  sel.disabled = false;
  orb.classList.remove("live", "muted", "connecting");
  muteBtn.hidden = true; endBtn.hidden = true;
  muteBtn.textContent = "Mute"; muteBtn.classList.remove("muted");
  setStatus("Call ended — tap to start again");
}

orb.addEventListener("click", () => { if (room) toggleMute(); else start(); });
muteBtn.addEventListener("click", toggleMute);
endBtn.addEventListener("click", end);
boot();

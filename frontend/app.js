"use strict";
const $ = id => document.getElementById(id);
const SLOTS = [["category", "Category"], ["colour", "Colour"], ["size", "Size"], ["brand", "Brand"], ["max_price", "Budget"]];
// The API is where the page came from, unless `?api=` names a server on this machine (the page
// served by frontend/run.sh on its own port). Only local addresses are accepted, so a link cannot
// point the page, and a typed API key, at someone else's server.
const apiBase = () => {
  try {
    const u = new URL(new URLSearchParams(location.search).get("api") || "");
    if (/^https?:$/.test(u.protocol) && ["localhost", "127.0.0.1", "[::1]"].includes(u.hostname)) return u.origin;
  } catch (_) { /* no or bad ?api= */ }
  return location.protocol === "file:" ? "http://127.0.0.1:8765" : location.origin;
};
const api = {base: apiBase(), ws: null, wsOpening: null, es: null};
let state = null, sent = "", info = {break_even_risk: 0.0387};

const key = () => $("key").value.trim();
const url = (path, params = {}) => {
  const q = new URLSearchParams(params); if (key()) q.set("api_key", key());
  return api.base + path + (q.toString() ? "?" + q : "");
};
// The stretch goal "a limit on wasted searches": the slider's last notch means no limit.
const searchLimit = () => { const v = Number($("limit").value); return v >= 6 ? null : v; };
const withLimit = params => { const v = searchLimit(); return v === null ? params : Object.assign({}, params, {max_wasted_searches: v}); };
const wsUrl = (path, params) => url(path, params).replace(/^http/, "ws");     // an absolute ws:// URL
const rupees = n => "Rs. " + Number(n).toLocaleString("en-IN");
const say = (msg = "") => { $("status").textContent = msg; };

function reset() {
  if (api.ws) { api.ws.onclose = null; api.ws.close(); api.ws = null; }
  api.wsOpening = null;                                          // a socket still opening is dropped when it opens
  if (api.es) { api.es.close(); api.es = null; }
  state = {words: 0, committedAt: null, notes: []}; sent = "";
  $("text").value = ""; $("text").disabled = false; $("example").value = ""; sampleText = "";
  $("chips").innerHTML = ""; $("conf").style.width = "0"; $("confnum").textContent = "0.00";
  $("flags").innerHTML = ""; $("reason").textContent = ""; $("risk").textContent = "";
  $("notes").innerHTML = ""; $("recap").textContent = "";
  $("slots").innerHTML = SLOTS.map(([k, label]) => `<div class="slot none" id="slot-${k}"><span>${label}</span><b>not mentioned</b></div>`).join("");
  setCard("commit", null, "");
  setCard("final", null, "");
  $("evaluation").classList.add("hidden"); say();
  document.querySelector(".thread").classList.add("fresh");
  updateAction();
}

function setCard(id, product, empty, extra = "", cls = "") {
  const el = $(id); el.className = "card " + (product ? cls : "empty");
  el.innerHTML = product
    ? `<h3>${esc(product.title)}</h3><div class="meta">${esc(product.brand)} · ${esc(product.colour)}${product.size ? " · size " + esc(product.size) : ""} · ${rupees(product.price)} · ${esc(product.product_id)}</div>${extra}`
    : esc(empty);
}
function esc(s) { return String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c])); }

function showWord(e) {
  const t = e.trace; state.words = e.seq;
  document.querySelector(".thread").classList.remove("fresh");
  const chip = document.createElement("span");
  chip.className = "chip" + (e.commit ? " commit" : t.settled ? "" : " hold");
  chip.innerHTML = esc(e.word) + (e.commit ? "<small>commit</small>" : "");
  chip.title = t.reason; $("chips").appendChild(chip);
  for (const [k] of SLOTS) {
    const v = t.filters[k], el = $("slot-" + k);
    el.className = "slot" + (v == null ? " none" : "");
    el.querySelector("b").textContent = v == null ? "not mentioned" : (k === "max_price" ? "up to " + rupees(v) : v);
  }
  $("conf").style.width = Math.round(t.confidence * 100) + "%"; $("confnum").textContent = t.confidence.toFixed(2);
  const flags = [];
  flags.push(t.settled ? ["settled", "ok"] : ["still changing", "warn"]);
  if (t.correction_pending) flags.push(["correction on its way", "warn"]);
  for (const s of t.pending_slots) flags.push(["number growing: " + s, "warn"]);
  for (const u of t.unresolved) flags.push(["not understood: " + u, "bad"]);
  if (t.searched) flags.push([`searched: ${t.n_candidates} match${t.n_candidates === 1 ? "" : "es"}`, "ok"]);
  $("flags").innerHTML = flags.map(([text, c]) => `<span class="flag ${c}">${esc(text)}</span>`).join("");
  $("reason").textContent = t.holding_back ? `${t.reason} (holding back: ${t.holding_back})` : t.reason;
  for (const n of t.notes || []) {                                  // what the agent made of each word
    state.notes.push(n);
    const row = document.createElement("div"); row.className = "note " + n.verdict.replace(/ /g, "-");
    row.innerHTML = `<b>${esc(n.word)}</b><span>${esc(n.verdict)}</span><i>${esc(n.detail)}</i>`;
    $("notes").appendChild(row);
  }
  $("notes").scrollTop = $("notes").scrollHeight;
  $("risk").textContent = t.risk == null ? "" : `chance a commit is wrong: ${(t.risk * 100).toFixed(1)}% (commits when below ${(info.break_even_risk * 100).toFixed(1)}%)`;
  if (e.commit) {
    state.committedAt = e.seq;
    setCard("commit", e.commit.product, "", `<div class="meta">committed after word ${e.seq}</div>`, "good");
  }
}

function recap() {
  const counts = {};
  for (const n of state.notes) counts[n.verdict] = (counts[n.verdict] || 0) + 1;
  const order = ["understood", "corrected", "translated", "guessed", "cue", "correction cue", "not in the shop", "ignored"];
  $("recap").textContent = "Heard " + state.words + " words: " + order.filter(k => counts[k]).map(k => `${counts[k]} ${k}`).join(", ");
}

function showFinal(f) {
  recap();
  const gaveUp = (f.not_matched || []).length ? `<div class="meta">Not what you asked for, because nothing in the shop fits everything: ${esc(f.not_matched.join("; "))}</div>` : "";
  const guess = f.guess_warning ? `<div class="meta warn"><strong>${esc(f.guess_warning.split(":")[0])}:</strong>${esc(f.guess_warning.slice(f.guess_warning.indexOf(":") + 1))}</div>` : "";
  const same = f.commit && f.commit.product_id === f.final_product_id;
  setCard("final", f.product, "Nothing matched.",
    `<div class="meta">${f.commit ? (same ? "same as the early commit" : "different from the early commit") : "no early commit"} · ${f.searches} search${f.searches === 1 ? "" : "es"}</div>${gaveUp}${guess}`, "good");
  if (f.final_product_id) {
    const b = document.createElement("button"); b.className = "accept"; b.textContent = "This is what I wanted";
    b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        const r = await fetch(url("/api/feedback"), {method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({words: $("text").value.trim().split(/\s+/), product_id: f.final_product_id})});
        const learned = (await r.json()).learned || [];
        b.textContent = learned.length ? "Remembered: " + learned.map(l => `${l.word} = ${l.value}`).join(", ") : "Thanks";
      } catch (_) { b.textContent = "Could not send"; }
    });
    $("final").appendChild(b);
  }
  if (f.evaluation) {
    const e = f.evaluation, ok = e.correct && e.wrong_commits === 0;
    const el = $("evaluation"); el.className = "card " + (ok ? "good" : "bad");
    el.innerHTML = `<h3>${e.correct ? "Right answer" : "Wrong answer"}${e.wrong_commits ? ", " + e.wrong_commits + " wrong commit" : ""}</h3>
      <div class="meta">score ${e.score.toFixed(3)} · ${e.early_words} word${e.early_words === 1 ? "" : "s"} early (best possible ${Math.round(e.oracle_share * f.words)}) · target ${esc(e.target_product ? e.target_product.title : e.target)}</div>`;
  }
  $("text").disabled = true; updateAction();
}

function onMessage(msg) {
  const e = JSON.parse(msg.data);
  if (e.type === "word") showWord(e);
  else if (e.type === "final") showFinal(e);
  else if (e.type === "error") say(e.error.message);
}

/* live: one WebSocket, a word goes out each time a space is typed */
// One socket per request. Words typed while it is still opening wait for that same socket (over a
// slow network a second socket would start a second agent session and mix the words up), and
// they are sent in the order they were typed.
function connect() {
  if (api.ws) return Promise.resolve(api.ws);
  if (api.wsOpening) return api.wsOpening;
  const opening = new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl("/api/ws", withLimit({agent: $("agent").value})));
    ws.onmessage = onMessage;
    ws.onopen = () => { if (api.wsOpening !== opening) { ws.close(); reject(); return; }   // reset meanwhile
                        api.wsOpening = null; api.ws = ws; resolve(ws); };
    ws.onerror = () => { if (api.wsOpening === opening) api.wsOpening = null;
                         say("Cannot connect. Is the server running (python -m server)? A wrong API key is refused too."); reject(); };
    ws.onclose = () => { if (api.ws === ws) api.ws = null; };
  });
  api.wsOpening = opening;
  return opening;
}
async function sendWord(w) { (await connect()).send(JSON.stringify({word: w})); }

$("text").addEventListener("input", async () => {
  const box = $("text");
  if (!box.value.startsWith(sent)) { box.value = sent; say("That word was already sent. Start a new request to change it."); return; }
  say();
  const tail = box.value.slice(sent.length), m = tail.match(/^\s*(\S+)\s/);
  if (!m) return;
  const word = m[1]; sent += m[0];
  try { await sendWord(word); } catch (_) {}
  box.dispatchEvent(new Event("input"));                  // several words at once (a paste)
});

async function finish() {
  const rest = $("text").value.slice(sent.length).trim();
  try {
    for (const w of rest.split(/\s+/).filter(Boolean)) await sendWord(w);
    sent = $("text").value;
    if (!state.words && !rest) { say("Type something first."); return; }
    (await connect()).send(JSON.stringify({finish: true}));
  } catch (_) {}
}
$("text").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); finish(); } });
/* "+" starts a new query; the arrow sends the typed words or replays the chosen sample */
function updateAction() {
  const b = $("act"), done = $("text").disabled, sample = $("example").value, typed = $("text").value.trim();
  if (sample && $("text").value !== sampleText) $("example").value = ""; sampleText = "";
  const rep = $("example").value;
  b.title = rep ? "Replay" : "Send"; b.hidden = done || (!rep && !typed);
  const t = $("text"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 160) + "px";
}
let sampleText = "";
$("act").addEventListener("click", () => { if ($("example").value) replay(); else finish(); });
// Reset (and +): stop the mic, whichever recogniser is on, then clear everything for a fresh request.
function resetAll() {
  if (voice) stopVoice(false);
  if (rec) { rec.userStopped = true; rec.stop(); }
  micState("idle"); reset(); $("text").focus();
}
$("plus").addEventListener("click", resetAll);
$("reset").addEventListener("click", resetAll);
$("text").addEventListener("input", updateAction);
$("delay").addEventListener("input", () => { $("delaynum").textContent = $("delay").value + " ms"; });

/* popups: Gemini-style menus that open above the box */
document.querySelectorAll("[data-pop]").forEach(btn => btn.addEventListener("click", ev => {
  ev.stopPropagation(); const p = btn.closest(".pop"), was = p.classList.contains("open");
  document.querySelectorAll(".pop.open").forEach(x => x.classList.remove("open"));
  if (!was) p.classList.add("open");
}));
const closePops = () => document.querySelectorAll(".pop.open").forEach(x => x.classList.remove("open"));
document.addEventListener("click", ev => { if (!ev.target.closest(".menu")) closePops(); });
document.addEventListener("keydown", ev => { if (ev.key === "Escape") closePops(); });
document.querySelectorAll("#modelpop .item").forEach(it => it.addEventListener("click", () => {
  document.querySelectorAll("#modelpop .item").forEach(x => x.classList.toggle("on", x === it));
  $("agent").value = it.dataset.v; $("modelname").textContent = it.dataset.n; closePops(); reset();
}));

$("limit").addEventListener("input", () => { const v = searchLimit(); $("limitnum").textContent = v === null ? "no limit" : String(v); });
$("limit").addEventListener("change", reset);                 // a new limit is a new connection

/* voice: the browser's speech recognition feeds words to the same path as typing */
// A word is sent once it can no longer change: all but the last word of what has been heard so far
// (the recogniser may still revise the word it is in the middle of), and every word once it is final.
const stableWords = (transcript, isFinal) => {
  const w = transcript.trim().split(/\s+/).filter(Boolean);
  return isFinal ? w : w.slice(0, -1);
};
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null, voiceSent = 0;
function feedVoice(transcript, isFinal) {
  const words = stableWords(transcript, isFinal);
  while (voiceSent < words.length) feedWord(words[voiceSent++]);
}
function feedWord(word) {
  $("text").value += word + " ";
  $("text").dispatchEvent(new Event("input"));                // the same path as typing a space
}
/* Two recognisers. The browser's own (Chrome, Edge: usually the stronger model, but it sends the audio to the
   browser's vendor and does not know our brand names) is used when it exists. Otherwise, or when it fails
   (offline, blocked, unsupported language), the server's Vosk is used: the page streams 16 kHz audio to
   /api/voice and gets stable words back, with brand names put back by sound and ten seconds of silence ending
   the request (a second click pauses it; Enter or the arrow gets the answer). `?voice=server` in the address forces the server's recogniser. */
const forceServer = new URLSearchParams(location.search).get("voice") === "server";
const WORKLET = `class Tap extends AudioWorkletProcessor{process(i){const c=i[0][0];if(c)this.port.postMessage(c.slice());return true}}registerProcessor("tap",Tap);`;
const BLOCK = 4000;                                              // 0.25 s of 16 kHz audio: the server counts silence in these
let voice = null;
const micState = s => {
  $("mic").classList.toggle("on", s === "on"); $("mic").classList.toggle("wait", s === "wait");
  if (s === "on") viz.start(voice); else viz.stop();
};
/* The visualiser: bars above the input box that follow the frequencies of the voice while the mic is on, and a
   ring on the mic button that grows with loudness. It only listens: nothing it does reaches the recogniser.
   With the server's recogniser it taps the stream and audio context startVoice already has; the browser's own
   recogniser gives the page no audio, so then it opens a stream of its own and closes it when the mic stops. */
const viz = (() => {
  const BARS = 64, LOW = 85, HIGH = 4000;                       // roughly the band speech lives in, in Hz
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  let run = null;                                                // {ctx, stream, own, src, an, raf, bars}
  function draw() {
    const r = run; if (!r) return;
    const cv = $("viz"), g = cv.getContext("2d"), dpr = window.devicePixelRatio || 1;
    const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const freq = new Uint8Array(r.an.frequencyBinCount), wave = new Float32Array(r.an.fftSize);
    r.an.getByteFrequencyData(freq); r.an.getFloatTimeDomainData(wave);
    let sq = 0; for (const v of wave) sq += v * v;
    const level = Math.min(1, Math.sqrt(sq / wave.length) * 12);   // loudness, 0 to 1
    const binHz = r.ctx.sampleRate / r.an.fftSize;
    for (let i = 0; i < BARS; i++) {                             // log-spaced bands so low and high voices both show
      const lo = LOW * Math.pow(HIGH / LOW, i / BARS), hi = LOW * Math.pow(HIGH / LOW, (i + 1) / BARS);
      const a = Math.floor(lo / binHz), b = Math.max(a + 1, Math.ceil(hi / binHz));
      let peak = 0; for (let k = a; k < b && k < freq.length; k++) peak = Math.max(peak, freq[k]);
      r.bars[i] = Math.max(Math.pow(peak / 255, 0.6), r.bars[i] * 0.86);   // boosted so quiet sounds rise too; falls back gently
    }
    g.clearRect(0, 0, w, h);
    g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--fg").trim() || "#fff";
    const line = Math.max(2, Math.round(2 * dpr));               // the flat line that still shows the mic is on
    if (calm.matches) {                                          // reduced motion: one quiet level meter
      g.fillRect(0, (h - line) / 2, Math.max(line, w * level), line);
    } else {
      const slot = w / BARS, bw = Math.max(line, Math.min(4 * dpr, slot * 0.5));
      g.beginPath();
      for (let i = 0; i < BARS; i++) {                           // thin rounded bars, mirrored about the middle
        const bh = Math.max(line, r.bars[i] * h), x = i * slot + (slot - bw) / 2, y = (h - bh) / 2;
        if (g.roundRect) g.roundRect(x, y, bw, bh, bw / 2); else g.rect(x, y, bw, bh);
      }
      g.fill();
      $("mic").style.setProperty("--lvl", level.toFixed(3));
    }
    r.raf = requestAnimationFrame(draw);
  }
  function begin(ctx, stream, own) {
    const src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser();
    an.fftSize = 4096; an.smoothingTimeConstant = 0.7; an.minDecibels = -85; an.maxDecibels = -40;   // a narrow range: ordinary speech fills the bars
    src.connect(an);                                             // an analyser needs no output: nothing is played
    run = {ctx, stream, own, src, an, raf: 0, bars: new Array(BARS).fill(0)};
    $("viz").classList.add("on"); $("mic").classList.add("live");
    draw();
  }
  async function start(v) {
    if (run || start.pending) return;                            // already showing (the browser recogniser restarts itself)
    if (v && v.ctx && v.stream) { begin(v.ctx, v.stream, false); return; }
    if (!navigator.mediaDevices || !window.AnalyserNode) return;  // no visualiser; the mic still works and pulses
    const ticket = start.pending = {};
    try {
      const stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}});
      if (start.pending !== ticket) { stream.getTracks().forEach(t => t.stop()); return; }   // the mic stopped meanwhile
      start.pending = null;
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") ctx.resume().catch(() => {});
      begin(ctx, stream, true);
    } catch (_) { if (start.pending === ticket) start.pending = null; }   // blocked: fall back to the plain pulse
  }
  function stop() {
    start.pending = null;
    $("viz").classList.remove("on"); $("mic").classList.remove("live"); $("mic").style.removeProperty("--lvl");
    const r = run; if (!r) return; run = null;
    cancelAnimationFrame(r.raf);
    const cv = $("viz"); cv.getContext("2d").clearRect(0, 0, cv.width, cv.height);
    try { r.src.disconnect(); } catch (_) {}
    if (r.own) { r.stream.getTracks().forEach(t => t.stop()); r.ctx.close().catch(() => {}); }
  }
  return {start, stop};
})();
function resampler(inRate, outRate) {
  const ratio = inRate / outRate; let pos = 0, rest = new Float32Array(0);
  return chunk => {
    const all = new Float32Array(rest.length + chunk.length); all.set(rest); all.set(chunk, rest.length);
    const out = []; let i = pos;
    while (i + ratio <= all.length) {
      let sum = 0, n = 0; for (let k = Math.floor(i); k < Math.floor(i + ratio); k++) { sum += all[k]; n++; }
      const v = Math.max(-1, Math.min(1, sum / (n || 1))); out.push(v < 0 ? v * 0x8000 : v * 0x7FFF); i += ratio;
    }
    rest = all.slice(Math.floor(i)); pos = i - Math.floor(i);
    return out;
  };
}
function stopVoice(andAnswer = false) {
  const v = voice; if (!v) return; voice = null;
  try { v.stream.getTracks().forEach(t => t.stop()); v.ctx.close(); } catch (_) {}
  try { if (v.ws.readyState === 1) v.ws.send(JSON.stringify({stop: true})); } catch (_) {}
  micState("idle");
  if (andAnswer && ($("text").value.trim() || state.words)) finish();
}
async function startVoice() {
  if ($("text").disabled) reset();
  micState("wait"); say("Starting the microphone...");
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}}); }
  catch (_) { micState("idle"); say("The microphone is blocked or missing. Allow it in the address bar (it works on localhost or https)."); return; }
  const ws = new WebSocket(wsUrl("/api/voice"));
  voice = {ws, stream, ctx: null};
  ws.onerror = () => { if (voice && voice.ws === ws) { stopVoice(false); say("Cannot reach the voice service. Is the server running?"); } };
  ws.onclose = () => { if (voice && voice.ws === ws) stopVoice(false); };
  ws.onmessage = async msg => {
    const m = JSON.parse(msg.data);
    if (m.type === "ready") {
      const ctx = new (window.AudioContext || window.webkitAudioContext)(); voice.ctx = ctx;
      await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], {type: "text/javascript"})));
      const node = new AudioWorkletNode(ctx, "tap"), down = resampler(ctx.sampleRate, m.sample_rate); let pending = [];
      node.port.onmessage = ev => {
        pending = pending.concat(down(ev.data));
        while (pending.length >= BLOCK && ws.readyState === 1) ws.send(Int16Array.from(pending.splice(0, BLOCK)).buffer);
      };
      ctx.createMediaStreamSource(stream).connect(node);
      micState("on"); say("Listening... say the request. Press the mic again to pause.");
    } else if (m.type === "partial") { if (voice && m.text) say("hearing: " + m.text);
    } else if (m.type === "word") { feedWord(m.word); if (m.note && voice) say(m.note);
    } else if (m.type === "over") { stopVoice(false); say("Paused after ten seconds of silence. Type the rest, or press Enter for the answer.");
    } else if (m.type === "idle") { stopVoice(false); say("Heard nothing for ten seconds, so the microphone stopped.");
    } else if (m.type === "error") {
      stopVoice(false);
      say(m.error.code === "voice_unavailable" && !Speech ? m.error.message + " This browser has no speech recognition of its own either." : m.error.message);
    }
  };
}
function startBrowserSpeech() {
  if (rec) { rec.stop(); return; }
  if ($("text").disabled) reset();
  rec = new Speech(); rec.lang = "en-IN"; rec.continuous = true; rec.interimResults = true; voiceSent = 0;
  let failed = null, stopped = false, lastHeard = Date.now();
  const watch = setInterval(() => { if (Date.now() - lastHeard > 10000) { clearInterval(watch); stopped = true; rec && rec.stop(); say("Heard nothing for ten seconds, so the microphone stopped."); } }, 500);
  rec.onresult = ev => {
    lastHeard = Date.now();
    let heard = "", final = true;
    for (let i = 0; i < ev.results.length; i++) { heard += ev.results[i][0].transcript + " "; final = final && ev.results[i].isFinal; }
    feedVoice(heard, final);
  };
  rec.onerror = ev => { if (ev.error !== "no-speech") { failed = ev.error; say("Speech recognition stopped: " + ev.error); } };
  rec.onend = () => {
    clearInterval(watch); const r = rec; rec = null;
    if (failed && ["network", "service-not-allowed", "language-not-supported"].includes(failed)) { micState("idle"); say("The browser's recogniser is not available (" + failed + "). Using the server's."); startVoice(); return; }
    if (!failed && !stopped && Date.now() - lastHeard < 10000 && r && !r.userStopped) {          // the browser ended it early: carry on
      voiceSent = 0; startBrowserSpeech(); return;
    }
    micState("idle");
  };
  rec.start(); micState("on"); say("Listening (the browser's recogniser)... say the request. Press the mic again to pause.");
}
$("mic").addEventListener("click", () => {
  if (voice) { stopVoice(false); say("Paused. Type the rest, or press Enter or the arrow for the answer, or press the mic to carry on."); }
  else if (rec) { rec.userStopped = true; rec.stop(); say("Paused. Type the rest, or press Enter or the arrow for the answer, or press the mic to carry on."); }
  else if (Speech && !forceServer) startBrowserSpeech();
  else startVoice();
});
window.agentxVoice = {stableWords};

/* replay: the server paces a whole request as server-sent events */
function replay() {
  const id = $("example").value, text = $("text").value.trim();
  if (!id && !text) { say("Pick a dev request, or type one, then press Replay."); return; }
  reset(); if (!id) $("text").value = text;
  $("text").disabled = true;
  const es = new EventSource(url("/api/replay", withLimit(id ? {example: id, agent: $("agent").value, delay_ms: $("delay").value}
                                                   : {text, agent: $("agent").value, delay_ms: $("delay").value})));
  api.es = es;
  es.addEventListener("start", e => { const s = JSON.parse(e.data); if (s.text) $("text").value = s.text; });
  es.addEventListener("word", onMessage); es.addEventListener("final", onMessage);
  es.addEventListener("done", () => es.close());
  es.onerror = () => { if (es.readyState === EventSource.CLOSED) return; es.close(); say("Replay failed (server not running, or a wrong API key)."); };
}
$("delay").addEventListener("input", () => { $("delaynum").textContent = $("delay").value + " ms"; });

async function loadExamples() {
  const set = $("sampleset").value, box = $("samples");
  try {
    const page = await (await fetch(url("/api/examples", {set, limit: 300}))).json();
    if (!page.items) throw new Error(page.error ? page.error.message : "no list");
    box.innerHTML = (set === "upload" ? `<div class="fromfile">${page.total} requests from your file. Ones with a target are scored.</div>` : "") +
      page.items.map(i => `<button class="item" data-id="${esc(i.id)}" data-text="${esc(i.text)}"><span><b>${esc(i.text)}</b></span></button>`).join("");
    box.querySelectorAll(".item").forEach(it => it.addEventListener("click", () => {
      reset(); $("example").value = it.dataset.id; sampleText = $("text").value = it.dataset.text; closePops(); updateAction(); $("text").focus();
    }));
  } catch (_) { box.textContent = "Could not load the requests (is the server running?)."; }
}
// A test file such as the organisers may hand over (dev.jsonl format: one JSON object per line with words or text and,
// to be scored, target; or a JSON array of those; or plain text, one request per line). The server keeps it in memory
// as the set "upload", so it is listed, replayed and scored like the built-in sets, with the kit's own scorer.
function addUploadOption(name, choose) {                       // the file shows in both lists: the samples and Results
  for (const sel of [$("sampleset"), $("set")]) {
    let opt = sel.querySelector('option[value="upload"]');
    if (!opt) { opt = document.createElement("option"); opt.value = "upload"; sel.appendChild(opt); }
    opt.textContent = "your file: " + name; if (choose) sel.value = "upload";
  }
}
$("upload").addEventListener("click", () => $("uploadfile").click());
$("uploadfile").addEventListener("change", async () => {
  const file = $("uploadfile").files[0]; if (!file) return;
  if (file.size > 5 * 1024 * 1024) { say("That file is over 5 MB."); return; }
  say("Uploading " + file.name + "...");
  try {
    const r = await fetch(url("/api/upload"), {method: "POST", headers: {"Content-Type": "application/json"},
                                               body: JSON.stringify({name: file.name, data: await file.text()})});
    const body = await r.json();
    if (!r.ok) { say(body.error ? body.error.message : "The server refused the file."); return; }
    addUploadOption(body.name, true);
    $("uploadfile").value = ""; await loadExamples();
    say(`${body.requests} requests kept, ${body.scorable} with a target (scored).` + (body.skipped.length ? ` ${body.skipped.length} lines had no words.` : "") + " Open Results to score the whole file.");
  } catch (_) { say("Could not upload (is the server running?)."); }
});
$("sampleset").addEventListener("change", loadExamples);

/* results tab */
async function loadResults() {
  const box = $("results");
  try {
    const r = await (await fetch(url("/api/results/" + $("set").value))).json(), s = r.summary, b = r.baseline;
    if (!s) { box.textContent = r.error ? r.error.message : "No results for this set."; return; }
    const row = (name, x, y) => `<tr><td>${name}</td><td>${x}</td><td>${y}</td></tr>`;
    box.innerHTML = `<table><tr><th></th><th>our agent</th><th>kit baseline</th></tr>
      ${row("requests", s.requests, b.requests)}${row("score", "<b>" + s.score.toFixed(1) + "</b>", b.score.toFixed(1))}
      ${row("accuracy", s.accuracy.toFixed(3), b.accuracy.toFixed(3))}${row("wrong early commits", s.wrong_commits, b.wrong_commits)}
      ${row("earliness", (s.early_share * 100).toFixed(1) + "%", (b.early_share * 100).toFixed(1) + "%")}${row("searches per request", s.searches.toFixed(2), b.searches.toFixed(2))}</table>
      <table><tr><th>by tag</th><th>requests</th><th>score</th><th>wrong commits</th></tr>
      ${Object.entries(r.by_tag).map(([t, x]) => `<tr><td>${t}</td><td>${x.requests}</td><td>${x.score.toFixed(1)}</td><td>${x.wrong_commits}</td></tr>`).join("")}</table>`;
  } catch (_) { box.textContent = "Could not load results (is the server running?)."; }
}
$("set").addEventListener("change", loadResults);

$("resultsbtn").addEventListener("click", () => { $("resultsdlg").showModal(); loadResults(); });
$("closedlg").addEventListener("click", () => $("resultsdlg").close());
$("resultsdlg").addEventListener("click", e => { if (e.target === $("resultsdlg")) $("resultsdlg").close(); });

/* the catalogue: search the shop's products by typing */
let catTimer = null, catShown = 0;
async function loadCatalogue(more) {
  const q = $("catq").value.trim(), box = $("cattable");
  try {
    const page = await (await fetch(url("/api/catalogue", {q, limit: 100, offset: more ? catShown : 0}))).json();
    if (!page.items) throw new Error();
    if (!more) { box.innerHTML = '<div class="prow head"><span>Id</span><span>Product</span><span>Brand</span><span>Category</span><span>Colour</span><span>Size</span><span class="n">Price</span></div>'; catShown = 0; }
    box.insertAdjacentHTML("beforeend", page.items.map(p => `<div class="prow" title="${esc(p.description)}"><span>${esc(p.product_id)}</span><span class="t">${esc(p.title)}</span><span>${esc(p.brand)}</span><span>${esc(p.category)}</span><span>${esc(p.colour)}</span><span>${esc(p.size || "")}</span><span class="n">${rupees(p.price)}</span></div>`).join(""));
    catShown += page.items.length;
    $("catcount").textContent = page.total ? `${catShown} of ${page.total} products` + (q ? ` for "${q}"` : "") : `No product matches "${q}".`;
    $("catmore").hidden = catShown >= page.total;
  } catch (_) { $("catcount").textContent = "Could not load the catalogue (is the server running?)."; }
}
$("catq").addEventListener("input", () => { clearTimeout(catTimer); catTimer = setTimeout(() => loadCatalogue(false), 120); });
$("catmore").addEventListener("click", () => loadCatalogue(true));
$("catbtn").addEventListener("click", () => { $("catdlg").showModal(); if (!$("cattable").children.length) loadCatalogue(false); $("catq").focus(); });
$("closecat").addEventListener("click", () => $("catdlg").close());
$("catdlg").addEventListener("click", e => { if (e.target === $("catdlg")) $("catdlg").close(); });

/* light and dark: the choice is remembered in this browser */
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("themebtn").textContent = theme === "light" ? "Dark mode" : "Light mode";
  try { localStorage.setItem("theme", theme); } catch (_) {}
}
$("themebtn").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"));
try { setTheme(localStorage.getItem("theme") === "light" ? "light" : "dark"); } catch (_) { setTheme("dark"); }

reset(); loadExamples();
fetch(url("/api/info")).then(r => r.json()).then(i => { info = i; if (i.upload) addUploadOption(i.upload.name, false); }).catch(() => {});

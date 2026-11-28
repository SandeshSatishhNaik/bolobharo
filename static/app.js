// BoloBharo ASHA app: a hands-free voice conversation in any of India's scheduled languages.
// Speech in: server speech-to-text when configured (all 22 languages), else the browser's.
// Speech out: browser voice for the language, else server text-to-speech, else on-screen text.
const $ = (s) => document.querySelector(s);
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const store = {
  get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};

const S = {
  form: null, langs: [], services: {}, commands: {},
  lang: store.get("bb.lang", "hi-IN"), pendingLang: null,
  session: null, state: "idle", mode: "type", last: null, turnId: 0,
  muted: store.get("bb.mute", "0") === "1", player: null, needUnlock: false,
  values: {}, awaiting: [], quiet: 0,
  rec: null, recorder: null, stream: null, ctx: null, analyser: null, wake: null, audio: null,
};

const L = () => S.langs.find((l) => l.code === S.lang) || S.langs[0];
const ui = (k, vars = {}) => (L()?.ui?.[k] || k).replace(/\{(\w+)\}/g, (_, n) => vars[n] ?? "");

async function api(path, body) {
  const res = await fetch(path, body ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  } : undefined);
  return res.json();
}

// ---------- small UI helpers ----------
function toast(text, ms = 3200) {
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { t.hidden = true; }, ms);
}

function bubble(who, text, en, voiceLang) {
  const div = document.createElement("div");
  div.className = `msg ${who}`;
  const p = document.createElement("span");
  p.dir = "auto";
  p.textContent = text;
  div.appendChild(p);
  if (who === "bot" && text) {
    const play = document.createElement("button");
    play.type = "button";
    play.className = "replay";
    play.textContent = "🔊";
    play.setAttribute("aria-label", "Play this reply");
    play.onclick = async () => {
      unlockAudio();
      stopListening();
      S.turnId += 1;
      await speak(text, voiceLang || S.lang);
      setState(S.state === "speaking" ? "idle" : S.state);
    };
    div.appendChild(play);
  }
  if (en && en !== text) {
    const small = document.createElement("small");
    small.textContent = en;
    div.appendChild(small);
  }
  $("#chat").appendChild(div);
  $("#chat").scrollTop = $("#chat").scrollHeight;
  return div;
}

function setState(state, caption) {
  S.state = state;
  $("#voice").dataset.state = state;
  const labels = { idle: ui("tap"), listening: ui("listening"), thinking: ui("thinking"),
    speaking: ui("speaking"), paused: ui("paused"), saved: ui("saved") };
  $("#stateText").textContent = labels[state] || "";
  if (caption !== undefined) $("#caption").textContent = caption;
}

function chime(up = true) {
  try {
    const ctx = S.ctx || new AudioContext();
    S.ctx = ctx;
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.frequency.value = up ? 660 : 440;
    o.frequency.linearRampToValueAtTime(up ? 880 : 330, ctx.currentTime + 0.12);
    g.gain.value = 0.06;
    g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.18);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.2);
    navigator.vibrate?.(up ? 25 : 12);
  } catch { /* audio blocked */ }
}

// ---------- language ----------
function fieldLabel(f) {
  const pack = L()?.pack ? S.lang : (L()?.prompts !== "native" ? L()?.prompts : "en-IN");
  return f.labels?.[pack] || f.labels?.["hi-IN"] || f.label;
}

function applyLanguage() {
  const l = L();
  if (!l) return;
  $("#langName").textContent = l.native;
  $("#welcomeLang").textContent = l.native;
  $("#start").textContent = ui("start");
  $("#newVisit").textContent = ui("new_visit");
  $("#typeToggle").textContent = ui("type");
  document.documentElement.lang = S.lang.split("-")[0];
  pickMode();
  updateVoiceTag();
  renderFields(S.values, S.awaiting);
  setState(S.state);
}

function setLang(code) {
  S.lang = code;
  store.set("bb.lang", code);
  applyLanguage();
  if (S.session && Object.keys(S.values).length === 0 && S.state !== "saved") newVisit();
  else if (S.session) S.pendingLang = code;
}

function openLangDialog() {
  const grid = $("#langGrid");
  grid.innerHTML = "";
  for (const l of S.langs) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "lang" + (l.code === S.lang ? " on" : "");
    b.innerHTML = `<b dir="auto"></b><small></small><span class="badges"></span>`;
    b.querySelector("b").textContent = l.native;
    b.querySelector("small").textContent = l.name;
    const badges = [];
    if (l.voice_in && (S.services.stt || SR)) badges.push("🎙");
    if (l.server_tts || hasVoice(l)) badges.push("🔊");
    if (!l.pack) badges.push(l.prompts === "native" ? "translated" : `prompts: ${S.langs.find((x) => x.code === l.prompts)?.native || "English"}`);
    b.querySelector(".badges").textContent = badges.join(" · ");
    b.onclick = () => { setLang(l.code); $("#langDialog").close(); };
    grid.appendChild(b);
  }
  $("#langHelp").textContent = S.services.stt
    ? "Cloud speech is on: all 22 scheduled languages can be spoken, and the language is detected automatically."
    : "Built-in packs for 12 languages work with no setup. Add a SARVAM_API_KEY on the server for all 22 with automatic language detection.";
  $("#langDialog").showModal();
}

async function updateVoiceTag() {
  $("#mute").textContent = S.muted ? "🔇" : "🔊";
  $("#mute").setAttribute("aria-pressed", S.muted ? "true" : "false");
  await voicesReady();
  const code = L()?.pack || L()?.prompts === "native" ? S.lang : L()?.prompts;
  $("#voiceTag").textContent = voiceLabel(code || S.lang);
}

function pickMode() {
  const l = L();
  S.mode = S.services.stt && window.MediaRecorder ? "server" : (SR && l?.browser ? "browser" : "type");
  $("#modeTag").textContent = { server: "☁ Indic speech", browser: "🎙 browser speech", type: "⌨ typing" }[S.mode];
  if (S.mode === "type") $("#typeForm").hidden = false;
}

// ---------- microphone + visualizer ----------
async function ensureMic() {
  if (S.stream) return S.stream;
  try {
    S.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    S.ctx = S.ctx || new AudioContext();
    const src = S.ctx.createMediaStreamSource(S.stream);
    S.analyser = S.ctx.createAnalyser();
    S.analyser.fftSize = 512;
    src.connect(S.analyser);
  } catch {
    toast("Microphone permission needed · माइक की अनुमति दें");
  }
  return S.stream;
}

function level() {
  if (!S.analyser) return 0;
  const buf = new Uint8Array(S.analyser.fftSize);
  S.analyser.getByteTimeDomainData(buf);
  let sum = 0;
  for (const v of buf) sum += ((v - 128) / 128) ** 2;
  return Math.sqrt(sum / buf.length);
}

function drawLoop() {
  requestAnimationFrame(drawLoop);
  const c = $("#viz");
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  if (c.width !== w * dpr) { c.width = w * dpr; c.height = h * dpr; }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const t = performance.now() / 1000, cx = w / 2, cy = h / 2 - 18, r = 62, n = 56;
  const st = S.state;
  let bins = null;
  if (st === "listening" && S.analyser) {
    bins = new Uint8Array(S.analyser.frequencyBinCount);
    S.analyser.getByteFrequencyData(bins);
  }
  const color = { listening: "#d64545", speaking: "#0f6b4f", thinking: "#c58a1a", saved: "#0f6b4f" }[st] || "#9aa5a0";
  g.strokeStyle = color;
  g.lineCap = "round";
  g.lineWidth = 3;
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2;
    let len = 4;
    if (bins) len = 4 + (bins[(i * 3) % 120] / 255) * 46;
    else if (st === "speaking") len = 8 + 18 * Math.abs(Math.sin(t * 5 + i * 0.5) * Math.sin(t * 1.7 + i));
    else if (st === "thinking") len = 4 + 14 * Math.max(0, Math.sin(t * 6 - i * 0.35));
    else len = 4 + 3 * Math.sin(t * 1.5 + i * 0.3);
    g.globalAlpha = st === "idle" || st === "paused" ? 0.35 : 0.9;
    g.beginPath();
    g.moveTo(cx + Math.cos(a) * r, cy + Math.sin(a) * r);
    g.lineTo(cx + Math.cos(a) * (r + len), cy + Math.sin(a) * (r + len));
    g.stroke();
  }
  g.globalAlpha = 1;
}

// ---------- speaking ----------
// Each reply tries, in order: Sarvam voice (when configured for the language), a browser voice
// that really matches the language, the server's offline voice, and finally text on screen.
// A voice that never starts (common in Chrome) is detected and the next one is used.
const SILENT_WAV = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=";
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const readMs = (text) => Math.min(5000, 1000 + text.length * 40);

function voicesReady() {
  if (!window.speechSynthesis) return Promise.resolve([]);
  const now = speechSynthesis.getVoices();
  if (now.length) return Promise.resolve(now);
  return new Promise((resolve) => {
    const done = () => resolve(speechSynthesis.getVoices());
    speechSynthesis.addEventListener("voiceschanged", done, { once: true });
    setTimeout(done, 1500);
  });
}

function voiceFor(code) {
  if (!window.speechSynthesis) return null;
  const l = S.langs.find((x) => x.code === code) || L();
  const want = (l.browser || l.code).toLowerCase();
  const base = want.split("-")[0];
  const norm = (v) => v.lang.toLowerCase().replace("_", "-");
  const score = (v) => (norm(v) === want ? 4 : 0) + (/natural|online|neural/i.test(v.name) ? 3 : 0)
    + (FEMALE.test(v.name) ? 6 : 0) - (MALE.test(v.name) ? 8 : 0);
  return speechSynthesis.getVoices().filter((v) => norm(v).split("-")[0] === base).sort((a, b) => score(b) - score(a))[0] || null;
}

// Female natural voices by name (Edge/Azure, Chrome, iOS, Windows); the Web Speech API has no gender field.
const FEMALE = /swara|ananya|aarti|kavya|aarohi|tanishaa|dhwani|sapna|sobhana|pallavi|shruti|vaani|subhasini|yashica|gul\b|neerja|aashi|kalpana|heera|lekha|google|female|woman/i;
const MALE = /madhur|hemant|prabhat|manohar|bashkar|valluvar|midhun|niranjan|gagan|sukant|mohan|priyom|salman|ojas|aarav|kunal|rehaan|male\b|\bman\b/i;

function goodVoice(v) {
  return !!v && FEMALE.test(v.name) && !MALE.test(v.name);
}

function hasVoice(l) {
  return !!voiceFor(l.code) || !!l.server_tts;
}

function voiceLabel(code) {
  const l = S.langs.find((x) => x.code === code);
  const v = voiceFor(code);
  if (S.muted) return "🔇 muted";
  if (l?.server_tts === "sarvam") return "🔊 Sarvam · natural female";
  if (goodVoice(v)) return `🔊 ${v.name.replace(/^(Microsoft|Google)\s*/, "").slice(0, 22)}`;
  if (l?.server_tts === "piper") return "🔊 natural female (offline)";
  if (v) return `🔊 ${v.name.replace(/^(Microsoft|Google)\s*/, "").slice(0, 22)}`;
  if (l?.server_tts) return "🔊 basic offline voice";
  return "🔇 text only";
}

function unlockAudio() {
  // Called from a tap, so later replies are allowed to play sound (autoplay rules, iOS).
  if (!S.player) { S.player = new Audio(); S.player.preload = "auto"; }
  S.player.src = SILENT_WAV;
  S.player.play().catch(() => {});
  if (window.speechSynthesis) {
    const u = new SpeechSynthesisUtterance(" ");
    u.volume = 0;
    speechSynthesis.speak(u);
  }
  S.needUnlock = false;
}

function stopSpeaking() {
  S.cancelBrowser?.();
  S.cancelAudio?.();
  S.ackAudio?.pause();
  window.speechSynthesis?.cancel();
}

function sentences(text) {
  // Short chunks: Chrome cuts long utterances (~15 s) and sometimes never fires onend.
  return (text.match(/[^.!?।॥۔؟]+[.!?।॥۔؟]*/g) || [text]).map((s) => s.trim()).filter(Boolean);
}

function speakBrowser(text, voice) {
  return new Promise((resolve) => {
    const parts = sentences(text);
    let i = 0, started = false, settled = false, current = null, quietSince = 0;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      clearInterval(watch);
      S.cancelBrowser = null;
      resolve(ok);
    };
    const next = () => {
      if (settled) return;
      if (i >= parts.length) return finish(true);
      const u = new SpeechSynthesisUtterance(parts[i++]);
      current = u;
      u.voice = voice; u.lang = voice.lang; u.rate = 0.9;
      u.onstart = () => { started = true; };
      u.onend = () => { if (current === u) next(); };
      u.onerror = (e) => finish(started || e.error === "interrupted" || e.error === "canceled");
      speechSynthesis.speak(u);
    };
    const t0 = performance.now();
    const watch = setInterval(() => {
      const busy = speechSynthesis.speaking || speechSynthesis.pending;
      if (!started && busy) started = true; // some browsers skip onstart
      if (!started && performance.now() - t0 > 2500) { speechSynthesis.cancel(); return finish(false); } // voice stalled
      if (started && !busy) {
        quietSince = quietSince || performance.now();
        if (performance.now() - quietSince > 600) { const u = current; current = null; if (u) next(); quietSince = 0; }
      } else quietSince = 0;
      if (speechSynthesis.paused) speechSynthesis.resume();
    }, 200);
    S.cancelBrowser = () => finish(true);
    speechSynthesis.cancel();
    next();
  });
}

async function speakServer(text, code) {
  let res;
  try {
    res = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, lang: code }) });
  } catch { return false; }
  if (res.status !== 200) return false;
  const url = URL.createObjectURL(await res.blob());
  if (!S.player) S.player = new Audio();
  const p = S.player;
  return new Promise((resolve) => {
    let settled = false;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      S.cancelAudio = null;
      p.onended = p.onerror = null;
      URL.revokeObjectURL(url);
      resolve(ok);
    };
    S.cancelAudio = () => { p.pause(); finish(true); };
    p.onended = () => finish(true);
    p.onerror = () => finish(false);
    p.src = url;
    p.play().catch((err) => {
      if (err.name === "NotAllowedError") {
        S.needUnlock = true;
        toast("🔊 Tap the mic once to turn on spoken replies");
      }
      finish(false);
    });
  });
}

function noVoiceNotice(code) {
  S.warned = S.warned || new Set();
  if (S.warned.has(code)) return;
  S.warned.add(code);
  const l = S.langs.find((x) => x.code === code);
  toast(`🔇 No voice for ${l?.native || code} on this device. Replies are shown as text. Run the Docker app for the offline voice.`, 6000);
}

async function speak(text, code) {
  stopSpeaking();
  if (!text) return;
  setState("speaking");
  if (S.muted) return wait(readMs(text));
  await voicesReady();
  const l = S.langs.find((x) => x.code === code);
  const voice = voiceFor(code);
  // Natural female first: Sarvam > a female browser voice > Piper > any browser voice > espeak.
  const server = l?.server_tts;
  const order = server === "sarvam" || (server === "piper" && !goodVoice(voice)) ? ["server", "browser"] : ["browser", "server"];
  for (const how of order) {
    if (how === "browser" && voice && await speakBrowser(text, voice)) return;
    if (how === "server" && l?.server_tts && await speakServer(text, code)) return;
  }
  noVoiceNotice(code);
  await wait(readMs(text));
}

// ---------- listening ----------
function isCommand(text) {
  const t = text.toLowerCase().trim();
  if (t.split(/\s+/).length > 4) return null;
  for (const [cmd, words] of Object.entries(S.commands)) {
    if (words.some((w) => t.includes(w.toLowerCase()))) return cmd;
  }
  return null;
}

async function listen() {
  if (S.state === "listening" || S.state === "thinking") return;
  if (S.mode === "type") { setState("idle"); $("#typeInput").focus(); return; }
  stopSpeaking();
  chime(true);
  setState("listening", "");
  if (S.mode === "server") return listenServer();
  return listenBrowser();
}

function silenceMs() {
  // Long pause allowed for her own narrative and "anything else"; short for quick answers.
  const st = S.last?.state;
  return st === "collect" || st === "more" ? 2200 : 1300;
}

function renderChips(chips = []) {
  const box = $("#chips");
  box.innerHTML = "";
  for (const c of chips.filter(Boolean)) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "chip-answer";
    b.dir = "auto";
    b.textContent = c;
    b.onclick = () => { unlockAudio(); stopSpeaking(); stopListening(); S.turnId += 1; renderChips([]); heard(c); };
    box.appendChild(b);
  }
}

function listenBrowser() {
  const rec = new SR();
  S.rec = rec;
  rec.lang = L().browser || S.lang;
  rec.interimResults = true;
  // Keep listening through short pauses (she may be examining the baby); stop on a longer silence.
  // Android Chrome repeats results in continuous mode, so it uses single-utterance mode.
  rec.continuous = !/Android/i.test(navigator.userAgent);
  let finalText = "", heardAt = 0;
  const started = performance.now(), quiet = silenceMs();
  const watch = setInterval(() => {
    const now = performance.now();
    if ((heardAt && now - heardAt > quiet) || (!heardAt && now - started > 8000)) { clearInterval(watch); try { rec.stop(); } catch { /* ended */ } }
  }, 200);
  rec.onresult = (e) => {
    heardAt = performance.now();
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript;
      if (e.results[i].isFinal) finalText += t + " "; else interim += t;
    }
    $("#caption").textContent = finalText + interim;
  };
  rec.onerror = (e) => {
    if (e.error === "language-not-supported") {
      toast(`${L().native}: this browser cannot listen in this language. Type, or enable cloud speech.`, 5000);
      S.mode = "type"; $("#typeForm").hidden = false;
    } else if (e.error === "not-allowed") {
      toast("Microphone permission needed · माइक की अनुमति दें");
    }
  };
  const turn = S.turnId;
  rec.onend = () => { clearInterval(watch); S.rec = null; if (turn === S.turnId) heard(finalText.trim()); };
  try { rec.start(); } catch { setState("paused"); }
}

async function listenServer() {
  const stream = await ensureMic();
  if (!stream) return setState("paused");
  const mime = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
  const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  S.recorder = recorder;
  const chunks = [];
  recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  let floor = 0.01, spoke = false, loudMs = 0, quietMs = 0, total = 0;
  const quiet = silenceMs();
  const step = 60;
  const timer = setInterval(() => {
    const v = level();
    total += step;
    if (total < 300) floor = Math.max(floor, v);
    const thr = Math.max(0.02, floor * 2.2);
    if (v > thr) { loudMs += step; quietMs = 0; if (loudMs > 150) spoke = true; } else { quietMs += step; loudMs = 0; }
    if ((spoke && quietMs > quiet) || (!spoke && total > 8000) || total > 28000) stop();
  }, step);
  const stop = () => { clearInterval(timer); if (recorder.state !== "inactive") recorder.stop(); };
  S.stopServer = stop;
  const turn = S.turnId;
  recorder.onstop = async () => {
    S.recorder = null;
    if (turn !== S.turnId) return;
    if (!spoke || !chunks.length) return heard("");
    setState("thinking", "…");
    try {
      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      const res = await fetch(`/api/stt?lang=unknown`, { method: "POST", headers: { "Content-Type": blob.type }, body: blob });
      const r = await res.json();
      if (r.error) toast(r.error);
      heard((r.transcript || "").trim(), r.lang);
    } catch {
      toast("Speech service unreachable");
      heard("");
    }
  };
  recorder.start(250);
}

function stopListening() {
  if (S.rec) S.rec.stop();
  if (S.recorder && S.stopServer) S.stopServer();
}

async function heard(text, detected) {
  chime(false);
  if (!text) {
    S.quiet += 1;
    if ($("#handsFree").checked && S.quiet < 3 && S.state !== "saved") { setState("idle"); return listen(); }
    return setState("paused", "");
  }
  S.quiet = 0;
  const cmd = isCommand(text);
  if (cmd === "repeat" && S.last) return reply(S.last, true);
  if (cmd === "new_visit") return newVisit();
  if (cmd === "stop") { setState("paused", ""); return; }
  // Automatic language switch when cloud speech is confident about a different language.
  if (detected && detected !== S.lang && text.split(/\s+/).length >= 3 && S.langs.some((l) => l.code === detected)) {
    S.lang = detected; store.set("bb.lang", detected); S.pendingLang = detected; applyLanguage();
    toast(`🌐 ${L().native}`);
  }
  await send(text);
}

// ---------- conversation ----------
async function prefetchAck(text, code) {
  // A short "ठीक है" in the server voice, played instantly while a slower reply is generated.
  S.ackUrl = null;
  const l = S.langs.find((x) => x.code === code);
  if (!text || !l?.server_tts || (l.server_tts !== "sarvam" && goodVoice(voiceFor(code)))) return;
  try {
    const res = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, lang: code }) });
    if (res.status === 200) S.ackUrl = URL.createObjectURL(await res.blob());
  } catch { /* optional */ }
}

async function send(text) {
  bubble("asha", text);
  setState("thinking", text);
  if (S.ackUrl && !S.muted) {
    S.ackAudio = new Audio(S.ackUrl);
    S.ackAudio.play().catch(() => {});
  }
  const body = { session: S.session, text };
  if (S.pendingLang) { body.lang = S.pendingLang; S.pendingLang = null; }
  let r;
  try { r = await api("/api/turn", body); } catch { toast("Server unreachable"); return setState("paused"); }
  if (r.error) { toast(r.error); return setState("paused"); }
  await reply(r);
}

async function reply(r, repeat = false) {
  S.last = r;
  const turn = ++S.turnId;
  if (!repeat) {
    bubble("bot", r.say, r.en, r.voice_lang);
    S.values = r.fields || S.values;
    S.awaiting = r.asking || (r.awaiting ? [r.awaiting] : []);
    renderNotes(r.notes || []);
    renderChips(r.chips || []);
    renderFields(S.values, S.awaiting);
    if (r.record) renderRecord(r.record);
  }
  $("#caption").textContent = r.say;
  await speak(r.say, r.voice_lang || S.lang);
  if (turn !== S.turnId) return; // a newer reply, a new visit or a replay took over
  await wait(250); // let the speaker go quiet before the mic opens
  if (turn !== S.turnId) return;
  if (r.state === "saved") {
    setState("saved", "✓");
    return;
  }
  if ($("#handsFree").checked) listen(); else setState("idle");
}

async function newVisit() {
  S.turnId += 1; // ignore anything still in flight from the previous visit
  stopListening();
  stopSpeaking();
  $("#chat").innerHTML = "";
  $("#result").innerHTML = "";
  S.values = {}; S.awaiting = []; renderNotes([]); renderChips([]); S.quiet = 0; S.pendingLang = null;
  renderFields({});
  const r = await api("/api/session", { asha: $("#asha").value, lang: S.lang });
  S.session = r.session;
  prefetchAck(r.ack, r.voice_lang);
  await reply({ ...r, state: "collect", fields: {} });
}

async function startVisit() {
  unlockAudio();
  $("#welcome").classList.add("gone");
  if (S.mode === "server") await ensureMic();
  else ensureMic(); // for the live meter; browser recognition does its own capture
  try { S.wake = await navigator.wakeLock?.request("screen"); } catch { /* optional */ }
  await newVisit();
}

// ---------- panels ----------
function renderNotes(notes) {
  const box = $("#notes");
  box.innerHTML = "";
  if (!notes.length) return;
  const h = document.createElement("h3");
  h.textContent = `📝 Notes for the ANM (${notes.length})`;
  box.appendChild(h);
  for (const n of notes) {
    const p = document.createElement("p");
    p.dir = "auto";
    p.textContent = n;
    box.appendChild(p);
  }
}

function renderFields(values = {}, awaiting = []) {
  if (!S.form) return;
  const list = $("#fields");
  const prev = new Set([...list.querySelectorAll("li.done")].map((li) => li.dataset.id));
  list.innerHTML = "";
  const req = S.form.fields.filter((f) => f.required);
  const done = req.filter((f) => values[f.id] != null).length;
  // Danger-sign sweeps are shown as one summary row each, not 8 separate rows.
  const sweeps = (S.form.groups || []).filter((g) => g.no_means_normal);
  const inSweep = new Set(sweeps.flatMap((g) => g.fields));
  const abnormal = (f) => values[f.id] != null && f.normal != null && (values[f.id] === "Yes") !== f.normal;
  for (const f of S.form.fields) {
    const v = values[f.id];
    if (inSweep.has(f.id) && !abnormal(f)) continue;
    if (!f.required && v == null) continue;
    const li = document.createElement("li");
    li.dataset.id = f.id;
    li.className = v != null ? "done" + (prev.has(f.id) ? "" : " pop") : awaiting.includes(f.id) ? "asking" : "";
    li.innerHTML = `<span class="lab"><b dir="auto"></b><small></small></span><span class="val"></span>`;
    li.querySelector("b").textContent = fieldLabel(f);
    li.querySelector("small").textContent = f.label;
    li.querySelector(".val").textContent = v != null ? (abnormal(f) ? "⚠ " + v : v) : awaiting.includes(f.id) ? "…" : "—";
    if (abnormal(f)) li.classList.add("alarm");
    list.appendChild(li);
  }
  for (const g of sweeps) {
    const fs = g.fields.map((id) => S.form.fields.find((x) => x.id === id)).filter(Boolean);
    const filled = fs.filter((f) => values[f.id] != null).length;
    const bad = fs.filter(abnormal).length;
    const asking = fs.some((f) => awaiting.includes(f.id));
    const li = document.createElement("li");
    li.className = asking ? "asking" : filled === fs.length ? (bad ? "done alarm" : "done") : "";
    li.innerHTML = `<span class="lab"><b></b><small></small></span><span class="val"></span>`;
    li.querySelector("b").textContent = g.label;
    li.querySelector("small").textContent = `${fs.length} checks`;
    li.querySelector(".val").textContent = asking ? "…" : filled < fs.length ? "—" : bad ? `⚠ ${bad} found` : "none";
    list.appendChild(li);
  }
  const circ = 2 * Math.PI * 15;
  $("#ringFg").style.strokeDasharray = `${circ}`;
  $("#ringFg").style.strokeDashoffset = `${circ * (1 - done / req.length)}`;
  $("#progressText").textContent = ui("filled", { n: done, m: req.length });
}

function renderRecord(r) {
  const box = $("#result");
  box.innerHTML = "";
  const card = document.createElement("div");
  card.className = "record" + (r.alerts.length ? " alert" : "");
  const head = document.createElement("h3");
  head.textContent = r.alerts.length ? "⚠ Danger signs found" : "✓ Saved · no danger signs";
  card.appendChild(head);
  const LEVEL = { urgent: "Refer now", refer: "Refer", counsel: "Advise" };
  const order = { urgent: 0, refer: 1, counsel: 2 };
  for (const a of [...r.alerts].sort((x, y) => order[x.level] - order[y.level])) {
    const row = document.createElement("div");
    row.className = `alert-row ${a.level}`;
    row.textContent = `${LEVEL[a.level] || "Refer"} · ${a.label}`;
    card.appendChild(row);
  }
  r.registers.forEach((reg, i) => {
    const sec = document.createElement("section");
    sec.style.animationDelay = `${i * 120}ms`;
    const h = document.createElement("h4");
    h.textContent = "✓ " + reg.name;
    sec.appendChild(h);
    const dl = document.createElement("dl");
    for (const [k, v] of Object.entries(reg.entries)) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = v;
      dl.append(dt, dd);
    }
    sec.appendChild(dl);
    card.appendChild(sec);
  });
  const foot = document.createElement("p");
  foot.className = "foot";
  foot.textContent = (r.zero_edit ? "Zero edits: saved on the first read-back." : `${r.edits} spoken correction(s) before saving.`)
    + ` · ${r.lang_native || ""}`;
  card.appendChild(foot);
  box.appendChild(card);
  if (r.alerts.length) toast("⚠ ANM alerted · " + r.alerts.map((a) => a.label).join(", "), 4500);
}

// ---------- boot ----------
async function init() {
  const [form, langs] = await Promise.all([api("/api/form"), api("/api/languages")]);
  S.form = form;
  S.langs = langs.languages;
  S.services = langs.services;
  S.commands = langs.commands;
  if (!S.langs.some((l) => l.code === S.lang)) S.lang = "hi-IN";
  $("#formTitle").textContent = form.title;
  $("#note").textContent = form.note;
  $("#envNote").textContent = [
    S.services.stt ? "☁ Indic cloud speech on (22 languages)" : (SR ? "🎙 Browser speech (Chrome/Edge)" : "⌨ This browser has no speech input; you can type"),
    S.services.translate ? "translation on" : "12 built-in language packs",
  ].join(" · ");
  $("#handsFree").checked = store.get("bb.hf", "1") === "1";
  $("#handsFree").onchange = (e) => store.set("bb.hf", e.target.checked ? "1" : "0");
  $("#start").onclick = startVisit;
  $("#pickLang").onclick = openLangDialog;
  $("#langBtn").onclick = openLangDialog;
  $("#newVisit").onclick = () => { unlockAudio(); $("#welcome").classList.add("gone"); newVisit(); };
  $("#mute").onclick = () => {
    S.muted = !S.muted;
    store.set("bb.mute", S.muted ? "1" : "0");
    if (S.muted) stopSpeaking();
    updateVoiceTag();
  };
  $("#orb").onclick = () => {
    if ($("#welcome").classList.contains("gone") === false) return startVisit();
    if (S.needUnlock) { unlockAudio(); if (S.last) return reply(S.last, true); }
    if (S.state === "speaking") { stopSpeaking(); listen(); }
    else if (S.state === "listening") stopListening();
    else if (S.state === "saved") newVisit();
    else if (S.state !== "thinking") listen();
  };
  $("#typeToggle").onclick = () => { $("#typeForm").hidden = !$("#typeForm").hidden; $("#typeInput").focus(); };
  $("#typeForm").onsubmit = (e) => {
    e.preventDefault();
    const t = $("#typeInput").value.trim();
    if (!t || !S.session) return;
    $("#typeInput").value = "";
    stopListening(); stopSpeaking();
    heard(t);
  };
  document.addEventListener("keydown", (e) => {
    if (e.code === "Space" && e.target === document.body) { e.preventDefault(); $("#orb").click(); }
  });
  if (window.speechSynthesis) {
    speechSynthesis.getVoices();
    speechSynthesis.onvoiceschanged = () => applyLanguage();
  }
  applyLanguage();
  renderFields({});
  drawLoop();
}

init();

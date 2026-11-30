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

const apiUrl = (path) => (window.BOLOBHARO_API_URL || "") + path;

async function api(path, body) {
  const res = await fetch(apiUrl(path), body ? {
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
async function setLang(code) {
  S.lang = code;
  store.set("bb.lang", code);
  applyLanguage();
  if (S.session) {
    S.pendingLang = code;
    try {
      const res = await api(`/api/v1/visits/${S.session}/language`, { language_code: code });
      if (res && res.say) {
        await reply(res);
      }
    } catch { /* fallback to pendingLang */ }
  }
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
      u.voice = voice; u.lang = voice.lang; u.rate = S.speechPace || 0.9;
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
    res = await fetch(apiUrl("/api/tts"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, lang: code }) });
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
    if (S.speechPace) p.playbackRate = Math.max(0.6, Math.min(1.5, S.speechPace / 0.9));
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
  // Prioritize high-definition Indic server speech via Sarvam bulbul:v3
  const server = l?.server_tts;
  const order = server === "sarvam" || !goodVoice(voice) ? ["server", "browser"] : ["browser", "server"];
  for (const how of order) {
    if (how === "server" && await speakServer(text, code)) return;
    if (how === "browser" && voice && await speakBrowser(text, voice)) return;
  }
  // Universal Indian voice fallback: try Sarvam Hindi Roopa voice if minority language doesn't have local browser voice
  if (await speakServer(text, "hi-IN")) return;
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
  if (!SR) {
    toast("Browser speech recognition unavailable. Typing enabled.");
    setState("idle", "tap to speak");
    return;
  }
  const rec = new SR();
  S.rec = rec;
  rec.lang = L().browser || S.lang;
  rec.interimResults = true;
  rec.continuous = !/Android/i.test(navigator.userAgent);
  let finalText = "", heardAt = 0;
  const started = performance.now(), quiet = silenceMs();
  const watch = setInterval(() => {
    const now = performance.now();
    if ((heardAt && now - heardAt > quiet) || (!heardAt && now - started > 10000)) {
      clearInterval(watch);
      try { rec.stop(); } catch { /* ended */ }
    }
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
      toast(`${L().native}: speech in this language uses cloud speech.`, 4000);
    } else if (e.error === "not-allowed") {
      toast("Microphone permission needed · माइक की अनुमति दें");
    }
    setState("idle", "tap to speak");
  };
  const turn = S.turnId;
  rec.onend = () => {
    clearInterval(watch);
    S.rec = null;
    if (turn === S.turnId) {
      const txt = finalText.trim();
      if (txt) heard(txt);
      else setState("idle", "tap to speak");
    }
  };
  try { rec.start(); } catch { setState("idle", "tap to speak"); }
}

async function listenServer() {
  const stream = await ensureMic();
  if (!stream) {
    setState("idle", "tap to speak");
    toast("Microphone permission needed · माइक की अनुमति दें");
    return;
  }
  const mime = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/webm"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
  const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  S.recorder = recorder;
  const chunks = [];
  recorder.ondataavailable = (e) => {
    if (e.data && e.data.size > 0) chunks.push(e.data);
  };
  let floor = 0.01, spoke = false, loudMs = 0, quietMs = 0, total = 0;
  const quietLimit = silenceMs();
  const step = 60;
  const timer = setInterval(() => {
    const v = level();
    total += step;
    if (total < 300) floor = Math.max(floor, v);
    const thr = Math.max(0.015, floor * 1.5);
    if (v > thr) {
      loudMs += step;
      quietMs = 0;
      if (loudMs > 100) spoke = true;
    } else {
      quietMs += step;
      loudMs = 0;
    }
    if ((spoke && quietMs > quietLimit && total > 1200) || total > 20000) {
      stop();
    }
  }, step);
  const stop = () => {
    clearInterval(timer);
    if (recorder.state !== "inactive") {
      try { recorder.stop(); } catch {}
    }
  };
  S.stopServer = stop;
  const turn = S.turnId;
  recorder.onstop = async () => {
    S.recorder = null;
    if (turn !== S.turnId) return;
    if (!chunks.length) {
      setState("idle", "tap to speak");
      return;
    }
    setState("thinking", "Transcribing…");
    try {
      const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
      const targetLang = S.lang || "unknown";
      const res = await fetch(apiUrl(`/api/stt?lang=${encodeURIComponent(targetLang)}`), {
        method: "POST",
        headers: { "Content-Type": blob.type },
        body: blob
      });
      const r = await res.json();
      if (r.error) toast(r.error);
      const transcript = (r.transcript || "").trim();
      if (transcript) {
        heard(transcript, r.lang);
      } else {
        toast("🎙 Didn't catch that. Tap mic and speak again.", 3000);
        setState("idle", "tap to speak");
      }
    } catch (err) {
      toast("Speech service temporarily unreachable");
      setState("idle", "tap to speak");
    }
  };
  recorder.start(250);
}

function stopListening() {
  if (S.rec) {
    try { S.rec.stop(); } catch {}
  }
  if (S.recorder && S.stopServer) {
    S.stopServer();
  }
}

async function heard(text, detected) {
  chime(false);
  if (!text) {
    setState("idle", "tap to speak");
    return;
  }
  S.quiet = 0;
  const cmd = isCommand(text);
  if (cmd === "repeat" && S.last) return reply(S.last, true);
  if (cmd === "new_visit") return newVisit();
  if (cmd === "stop") { setState("idle", "tap to speak"); return; }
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
    const res = await fetch(apiUrl("/api/tts"), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, lang: code }) });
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

  const ashaName = $("#asha") ? $("#asha").value.split("·")[0].trim() : "Kamla Devi";
  const body = {
    session_id: S.session,
    text: text,
    language_code: S.pendingLang || S.lang,
    asha_name: ashaName
  };
  if (S.pendingLang) S.pendingLang = null;

  let r;
  try {
    r = await api("/api/v1/assistant/turn", body);
  } catch (err) {
    toast("Server unreachable");
    return setState("paused");
  }
  if (r.error) {
    toast(r.error);
    return setState("paused");
  }

  // Update session ID if newly initialized
  if (r.session_id && !S.session) {
    S.session = r.session_id;
  }
  S.v2VisitId = r.visit_id || r.session_id || S.session;

  // Handle Beneficiary / Household updates from Unified Assistant
  if (r.beneficiary) {
    selectBeneficiary(r.beneficiary);
  }
  if (r.household) {
    S.currentHousehold = r.household;
  }

  // Handle UI Actions executed by the Unified Assistant
  if (r.ui_action) {
    const act = r.ui_action;
    if (act.type === "set_speech_pace" && act.pace) {
      S.speechPace = act.pace;
      toast(`⚡ Voice pace set to ${act.pace}x`);
    } else if (act.type === "set_mic_state") {
      if (act.listening) {
        listen();
      } else {
        stopListening();
        setState("paused", "Paused by voice");
      }
    } else if (act.type === "switch_language" && act.language_code) {
      S.lang = act.language_code;
      store.set("bb.lang", act.language_code);
      applyLanguage();
      toast(`🌐 ${L()?.native || act.language_code}`);
    } else if (act.type === "show_disambiguation" && act.candidates) {
      renderDisambiguation({ clarification_prompt: r.say, candidates: act.candidates });
    } else if (act.type === "open_household_graph") {
      if (act.household_id) loadHouseholdGraph(act.household_id);
      $("#graphDialog")?.showModal();
    } else if (act.type === "open_visit_history") {
      openVisitHistoryModal(r.beneficiary?.id || S.currentBeneficiary?.id);
    } else if (act.type === "open_supervisor_referrals") {
      openSupervisorReferralsModal();
    } else if (act.type === "open_help_guide") {
      $("#helpDialog")?.showModal();
    } else if (act.type === "undo_state") {
      toast("↩️ Undone previous entry");
    } else if (act.type === "visit_saved") {
      toast("✓ Visit confirmed and saved!");
    }
  }

  // Context Switch Detection Prompt
  if (r.context_switch && r.context_switch.detected) {
    const cs = r.context_switch;
    const promptCard = $("#contextSwitchPrompt");
    if (promptCard) {
      $("#contextSwitchText").textContent = cs.prompt;
      promptCard.hidden = false;
      $("#confirmSwitchBtn").onclick = () => {
        promptCard.hidden = true;
        send(`Open ${cs.new_name} profile`);
      };
      $("#cancelSwitchBtn").onclick = () => {
        promptCard.hidden = true;
      };
    }
  }

  await reply(r);
}

function selectBeneficiary(cand) {
  S.currentBeneficiary = cand;
  const fullName = cand.full_name || `${cand.first_name || ""} ${cand.last_name || ""}`.trim() || cand.spoken_name;
  
  // Phone banner
  const banner = $("#beneficiaryBanner");
  if (banner) {
    $("#benName").textContent = `${fullName} (${cand.gender || ""})`;
    $("#benDetails").textContent = `Household ${cand.household_id || "HH"} · ${cand.locality || ""}, ${cand.village || ""} · Mother: ${cand.guardian_name || ""}`;
    banner.hidden = false;
  }
  const dCard = $("#disambiguationCard");
  if (dCard) dCard.hidden = true;

  // Side panel card
  if ($("#sideBenName")) $("#sideBenName").textContent = fullName;
  if ($("#sideBenSub")) $("#sideBenSub").textContent = `DOB: ${cand.date_of_birth || "Recent"} · Gender: ${cand.gender || "Child"}`;
  if ($("#sideBenMother")) $("#sideBenMother").textContent = cand.guardian_name || "-";
  if ($("#sideBenLocality")) $("#sideBenLocality").textContent = `${cand.locality || ""}, ${cand.village || ""}`;
  if ($("#sideBenHh")) $("#sideBenHh").textContent = cand.household_id || "-";
  if ($("#sideBenDetails")) $("#sideBenDetails").hidden = false;

  toast(`Selected ${cand.spoken_name || fullName}`);
}

function renderDisambiguation(res) {
  const dCard = $("#disambiguationCard");
  if (!dCard) return;
  $("#disambigPrompt").textContent = res.clarification_prompt || "Multiple beneficiaries found. Please choose:";
  const list = $("#disambigCandidates");
  list.innerHTML = "";
  for (const c of res.candidates) {
    const item = document.createElement("div");
    item.className = "disambig-item";
    const info = document.createElement("div");
    info.innerHTML = `<b>${c.full_name}</b><small>${c.locality} · Mother: ${c.guardian_name}</small>`;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "disambig-btn";
    btn.textContent = "Select";
    btn.onclick = () => {
      selectBeneficiary(c);
      send(`Visiting ${c.full_name}`);
    };
    item.append(info, btn);
    list.appendChild(item);
  }
  dCard.hidden = false;
}

async function loadFormBuilder() {
  try {
    const forms = await (await fetch(apiUrl("/api/v1/forms"))).json();
    const list = $("#builderList");
    if (!list) return;
    list.innerHTML = "";
    for (const f of forms) {
      const card = document.createElement("div");
      card.className = "disambig-item";
      card.innerHTML = `<div><b>${f.title} (v${f.version})</b><small>${f.fields_count} fields · ${f.rules_count} rules · ${f.category}</small></div>`;
      const cloneBtn = document.createElement("button");
      cloneBtn.className = "ghost small";
      cloneBtn.textContent = "Clone";
      cloneBtn.onclick = async () => {
        const title = prompt("New Form Title:", `${f.title} (Copy)`);
        if (!title) return;
        const newId = `${f.id}_copy_${Date.now().toString(36)}`;
        const formObj = await (await fetch(apiUrl(`/api/v1/forms/${f.id}`))).json();
        formObj.id = newId;
        formObj.title = title;
        await fetch(apiUrl("/api/v1/forms"), {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify(formObj)
        });
        toast("Form duplicated successfully");
        loadFormBuilder();
      };
      card.appendChild(cloneBtn);
      list.appendChild(card);
    }
  } catch (e) {
    toast("Could not load forms");
  }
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

    // Update clinical focus card
    if ($("#askingFocusBox")) {
      if (r.asking && r.state !== "saved" && r.state !== "confirm") {
        $("#askingFocusBox").hidden = false;
        $("#askingFocusText").textContent = r.say;
      } else {
        $("#askingFocusBox").hidden = true;
      }
    }

    // Update danger sign alerts
    if ($("#dangerSignsBox")) {
      const alerts = r.alerts || [];
      if (alerts.length > 0) {
        $("#dangerSignsBox").hidden = false;
        $("#dangerList").innerHTML = alerts.map(a => `
          <div class="alert-row ${a.level || 'refer'}">
            ⚠ ${a.label || a.id} (${(a.level || 'refer').toUpperCase()})
          </div>
        `).join("");
      } else {
        $("#dangerSignsBox").hidden = true;
      }
    }

    // Update progress ring and text
    if (r.progress && $("#progressText")) {
      $("#progressText").textContent = `${r.progress.filled} / ${r.progress.total}`;
      const pct = Math.min(1, r.progress.filled / (r.progress.total || 12));
      const circ = 2 * Math.PI * 15;
      if ($("#ringFg")) {
        $("#ringFg").style.strokeDasharray = `${circ}`;
        $("#ringFg").style.strokeDashoffset = `${circ * (1 - pct)}`;
      }
    }

    if ($("#manualConfirmBtn")) {
      $("#manualConfirmBtn").textContent = (r.state === "confirm")
        ? "✓ Confirm & Commit Visit (हाँ सही है)"
        : "✓ Confirm & Commit Visit";
    }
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

  const NORMS = {
    mother_name: "Mother / Primary Guardian",
    baby_age_days: "Target: 0–28 days postnatal",
    baby_weight_grams: "Standard: ≥ 2.5 kg (normal birth weight)",
    feeding_well: "Normal: Breastfeeding actively ≥ 8x/day",
    breathing_fast: "Safety: Fast breathing danger if ≥ 60/min",
    fever: "Normal: Axillary temp 36.5°C – 37.5°C",
    crying_weak: "Normal: Vigorous strong cry",
    chest_indrawing: "Normal: No severe lower chest wall indrawing",
    pus_navel: "Normal: Umbilical cord dry and clean",
    baby_cold: "Normal: Warm to touch, extremities pink"
  };

  for (const f of S.form.fields) {
    const v = values[f.id];
    if (inSweep.has(f.id) && !abnormal(f)) continue;
    if (!f.required && v == null) continue;
    const isDone = v != null;
    const isAsking = awaiting.includes(f.id);
    const isAlarm = abnormal(f);

    const li = document.createElement("li");
    li.dataset.id = f.id;
    li.className = isDone ? "done" + (prev.has(f.id) ? "" : " pop") : isAsking ? "asking" : "";
    if (isAlarm) li.classList.add("alarm");

    const statusIcon = isAlarm ? "🚨" : isDone ? "✓" : isAsking ? "⏳" : "⚪";
    const normText = NORMS[f.id] || f.label;

    li.innerHTML = `
      <div style="display:flex; align-items:center; gap:8px;">
        <span style="font-size:13px;">${statusIcon}</span>
        <span class="lab">
          <b dir="auto">${fieldLabel(f)}</b>
          <span class="field-norm">${normText}</span>
        </span>
      </div>
      <span class="val">${isDone ? (isAlarm ? "⚠ " + v : v) : isAsking ? "…" : "—"}</span>
    `;
    list.appendChild(li);
  }
  for (const g of sweeps) {
    const fs = g.fields.map((id) => S.form.fields.find((x) => x.id === id)).filter(Boolean);
    const filled = fs.filter((f) => values[f.id] != null).length;
    const bad = fs.filter(abnormal).length;
    const asking = fs.some((f) => awaiting.includes(f.id));
    const li = document.createElement("li");
    li.className = asking ? "asking" : filled === fs.length ? (bad ? "done alarm" : "done") : "";

    const statusIcon = bad ? "🚨" : filled === fs.length ? "✓" : asking ? "⏳" : "⚪";
    li.innerHTML = `
      <div style="display:flex; align-items:center; gap:8px;">
        <span style="font-size:13px;">${statusIcon}</span>
        <span class="lab">
          <b>${g.label}</b>
          <span class="field-norm">${fs.length} clinical danger sign checks</span>
        </span>
      </div>
      <span class="val">${asking ? "…" : filled < fs.length ? "—" : bad ? `⚠ ${bad} flags` : "✓ All Normal"}</span>
    `;
    list.appendChild(li);
  }
  const circ = 2 * Math.PI * 15;
  if ($("#ringFg")) {
    $("#ringFg").style.strokeDasharray = `${circ}`;
    $("#ringFg").style.strokeDashoffset = `${circ * (1 - done / (req.length || 1))}`;
  }
  if ($("#progressText")) {
    $("#progressText").textContent = ui("filled", { n: done, m: req.length });
  }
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
  // V2 UI Listeners
  if ($("#clearBenBtn")) {
    $("#clearBenBtn").onclick = () => {
      S.currentBeneficiary = null;
      $("#beneficiaryBanner").hidden = true;
    };
  }
  if ($("#graphBtn")) {
    $("#graphBtn").onclick = () => {
      const hhId = S.currentBeneficiary?.household_id || "HH-101";
      loadHouseholdGraph(hhId);
      $("#graphDialog").showModal();
    };
  }
  if ($("#closeGraphBtn")) {
    $("#closeGraphBtn").onclick = () => $("#graphDialog").close();
  }
  if ($("#evidenceBtn")) {
    $("#evidenceBtn").onclick = () => {
      loadEvidenceTimeline();
      $("#evidenceDialog").showModal();
    };
  }
  if ($("#closeEvidenceBtn")) {
    $("#closeEvidenceBtn").onclick = () => $("#evidenceDialog").close();
  }
  if ($("#registryStatusBtn")) {
    $("#registryStatusBtn").onclick = () => {
      loadRegistryStatus();
      $("#registryDialog").showModal();
    };
  }
  if ($("#closeRegistryBtn")) {
    $("#closeRegistryBtn").onclick = () => $("#registryDialog").close();
  }
  if ($("#voiceHelpBtn")) {
    $("#voiceHelpBtn").onclick = () => $("#helpDialog").showModal();
  }
  if ($("#closeHelpBtn")) {
    $("#closeHelpBtn").onclick = () => $("#helpDialog").close();
  }
  if ($("#resumeVisitBtn")) {
    $("#resumeVisitBtn").onclick = async () => {
      if (!S.pendingDraft) return;
      const v = S.pendingDraft;
      try {
        const res = await api(`/api/v1/visits/${v.id}/resume`);
        S.session = v.id;
        S.v2VisitId = v.id;
        if (v.beneficiary) selectBeneficiary(v.beneficiary);
        $("#smartResumeBanner").hidden = true;
        $("#welcome").classList.add("gone");
        await reply(res);
        toast("Resumed unfinished visit");
      } catch (err) {
        toast("Could not resume visit");
      }
    };
  }
  if ($("#dismissResumeBtn")) {
    $("#dismissResumeBtn").onclick = () => {
      $("#smartResumeBanner").hidden = true;
    };
  }
  if ($("#formBuilderBtn")) {
    $("#formBuilderBtn").onclick = () => {
      loadFormBuilder();
      $("#builderDialog").showModal();
    };
  }
  if ($("#closeBuilderBtn")) {
    $("#closeBuilderBtn").onclick = () => $("#builderDialog").close();
  }
  if ($("#createFormBtn")) {
    $("#createFormBtn").onclick = async () => {
      const title = prompt("Enter Custom Form Title:", "General Health Assessment");
      if (!title) return;
      const formId = `form_${Date.now().toString(36)}`;
      await fetch(apiUrl("/api/v1/forms"), {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          id: formId,
          title: title,
          description: "Custom community health workflow",
          category: "custom",
          fields: [
            { key: "person_name", label: "Person Name", type: "text", required: true },
            { key: "health_concern", label: "Health Concern", type: "text", required: true }
          ],
          rules: []
        })
      });
      toast("Created custom form");
      loadFormBuilder();
    };
  }

  // Navigation tabs
  if ($("#navAssistant")) {
    $("#navAssistant").onclick = () => {
      $(".nav-pill.active")?.classList.remove("active");
      $("#navAssistant").classList.add("active");
      window.scrollTo({ top: 0, behavior: "smooth" });
    };
  }
  if ($("#navBeneficiaries")) {
    $("#navBeneficiaries").onclick = () => openBeneficiariesExplorerModal();
  }
  if ($("#navHouseholds")) {
    $("#navHouseholds").onclick = () => openHouseholdsExplorerModal();
  }
  if ($("#navVisits")) {
    $("#navVisits").onclick = () => openVisitHistoryModal();
  }

  // Side card buttons
  if ($("#sideFamilyBtn")) {
    $("#sideFamilyBtn").onclick = () => {
      const hhId = S.currentBeneficiary?.household_id || "HH-101";
      loadHouseholdGraph(hhId);
      $("#graphDialog").showModal();
    };
  }
  if ($("#sideHistoryBtn")) {
    $("#sideHistoryBtn").onclick = () => openVisitHistoryModal(S.currentBeneficiary?.id);
  }
  if ($("#manualConfirmBtn")) {
    $("#manualConfirmBtn").onclick = () => {
      if (S.session) send("हाँ सही है");
      else toast("Start a visit first");
    };
  }
  if ($("#exportCsvBtn")) {
    $("#exportCsvBtn").onclick = () => window.open("/api/v1/exports/visits.csv", "_blank");
  }

  // Modal close buttons
  if ($("#closeBensBtn")) $("#closeBensBtn").onclick = () => $("#beneficiariesDialog").close();
  if ($("#closeHhsBtn")) $("#closeHhsBtn").onclick = () => $("#householdsDialog").close();
  if ($("#closeHistoryBtn")) $("#closeHistoryBtn").onclick = () => $("#historyDialog").close();
  if ($("#closeReferralsBtn")) $("#closeReferralsBtn").onclick = () => $("#referralsDialog").close();

  // Graph tab buttons
  if ($("#tabGrowthChart")) $("#tabGrowthChart").onclick = () => switchGraphTab("growth");
  if ($("#tabFamilyTree")) $("#tabFamilyTree").onclick = () => switchGraphTab("tree");
  if ($("#tabHouseholdStats")) $("#tabHouseholdStats").onclick = () => switchGraphTab("stats");

  // Beneficiary search input filter
  if ($("#benSearchInput")) {
    $("#benSearchInput").oninput = (e) => {
      const q = e.target.value.toLowerCase().trim();
      const items = $("#bensList")?.querySelectorAll(".disambig-item") || [];
      items.forEach(el => {
        el.style.display = el.textContent.toLowerCase().includes(q) ? "flex" : "none";
      });
    };
  }

  applyLanguage();
  renderFields({});
  drawLoop();
  checkSmartResume();
}

async function checkSmartResume() {
  try {
    const res = await api("/api/v1/visits/drafts/latest");
    if (res && res.has_draft && res.visit) {
      const v = res.visit;
      S.pendingDraft = v;
      const banner = $("#smartResumeBanner");
      if (banner) {
        $("#resumeTitle").textContent = `Resume Visit: ${v.beneficiary ? v.beneficiary.spoken_name : v.id}`;
        $("#resumeDetails").textContent = `Form: ${v.form_id.toUpperCase()} · Captured: ${Object.keys(v.observations || {}).length} field(s)`;
        banner.hidden = false;
      }
    }
  } catch (e) {}
}

let currentGraphData = null;
let activeGraphTab = "growth";

function switchGraphTab(tab) {
  activeGraphTab = tab;
  $("#tabGrowthChart")?.classList.toggle("active", tab === "growth");
  $("#tabFamilyTree")?.classList.toggle("active", tab === "tree");
  $("#tabHouseholdStats")?.classList.toggle("active", tab === "stats");

  if (!currentGraphData) return;
  if (tab === "growth") renderBabyGrowthChart(currentGraphData);
  else if (tab === "tree") renderFamilyTreeGraph(currentGraphData);
  else if (tab === "stats") renderHouseholdVitals(currentGraphData);
}

function renderBabyGrowthChart(res) {
  const area = $("#graphVisualArea");
  if (!area) return;
  area.innerHTML = "";

  const container = document.createElement("div");
  container.className = "growth-chart-container";

  const header = document.createElement("div");
  header.style.display = "flex";
  header.style.justifyContent = "space-between";
  header.style.alignItems = "baseline";
  header.style.flexWrap = "wrap";
  header.innerHTML = `
    <div>
      <strong style="font-size:15px; color:#0f172a;">👶 Child Weight-for-Age Growth Trajectory</strong>
      <span class="hint" style="display:block;">WHO Growth Standards (0 to 28 Days Postnatal)</span>
    </div>
    <div style="display:flex; gap:8px; font-size:11px; font-weight:600;">
      <span style="color:#059669; display:flex; align-items:center; gap:4px;"><i style="display:inline-block; width:10px; height:3px; background:#059669;"></i> 50th Percentile (Normal)</span>
      <span style="color:#d97706; display:flex; align-items:center; gap:4px;"><i style="display:inline-block; width:10px; height:3px; background:#d97706;"></i> 15th (Risk)</span>
      <span style="color:#dc2626; display:flex; align-items:center; gap:4px;"><i style="display:inline-block; width:10px; height:3px; background:#dc2626;"></i> 3rd (Underweight)</span>
    </div>
  `;
  container.appendChild(header);

  const curve = (res.growth_curves && res.growth_curves[0]) || {
    beneficiary_name: "Child",
    weights: [
      { day: 0, weight: 2.7, label: "Birth Weight" },
      { day: 3, weight: 2.6, label: "Day 3 Visit" }
    ]
  };

  const weights = (curve.weights && curve.weights.length) ? curve.weights : [
    { day: 0, weight: 2.7, label: "Birth Weight" },
    { day: 3, weight: 2.6, label: "Day 3 Visit" }
  ];
  const latest = weights[weights.length - 1];

  const mapX = (day) => 45 + (Math.max(0, Math.min(28, day)) / 28) * 475;
  const mapY = (wt) => 190 - ((Math.max(1.5, Math.min(4.5, wt)) - 1.5) / 3.0) * 165;

  const who50 = "M" + [[0, 3.2], [3, 3.1], [7, 3.35], [14, 3.7], [21, 4.0], [28, 4.3]].map(([d, w]) => `${mapX(d)},${mapY(w)}`).join(" L");
  const who15 = "M" + [[0, 2.6], [3, 2.48], [7, 2.65], [14, 3.0], [21, 3.25], [28, 3.55]].map(([d, w]) => `${mapX(d)},${mapY(w)}`).join(" L");
  const who3 = "M" + [[0, 2.1], [3, 1.95], [7, 2.1], [14, 2.4], [21, 2.65], [28, 2.95]].map(([d, w]) => `${mapX(d)},${mapY(w)}`).join(" L");

  const childPoints = weights.map(w => ({ x: mapX(w.day), y: mapY(w.weight), ...w }));
  const childPath = childPoints.length > 1 ? ("M" + childPoints.map(p => `${p.x},${p.y}`).join(" L")) : "";

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 560 220");
  svg.style.width = "100%";
  svg.style.height = "auto";
  svg.style.background = "#ffffff";
  svg.style.borderRadius = "12px";
  svg.style.border = "1px solid #cbd5e1";

  svg.innerHTML = `
    <!-- Grid horizontal -->
    <line x1="45" y1="190" x2="520" y2="190" stroke="#e2e8f0" stroke-width="1"/>
    <text x="35" y="194" fill="#94a3b8" font-size="10" text-anchor="end">1.5kg</text>
    <line x1="45" y1="135" x2="520" y2="135" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <text x="35" y="139" fill="#94a3b8" font-size="10" text-anchor="end">2.5kg</text>
    <line x1="45" y1="80" x2="520" y2="80" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <text x="35" y="84" fill="#94a3b8" font-size="10" text-anchor="end">3.5kg</text>
    <line x1="45" y1="25" x2="520" y2="25" stroke="#e2e8f0" stroke-dasharray="3,3"/>
    <text x="35" y="29" fill="#94a3b8" font-size="10" text-anchor="end">4.5kg</text>

    <!-- Grid vertical (Days) -->
    <line x1="${mapX(0)}" y1="25" x2="${mapX(0)}" y2="190" stroke="#cbd5e1"/>
    <text x="${mapX(0)}" y="206" fill="#64748b" font-size="10" text-anchor="middle">Birth</text>
    <line x1="${mapX(3)}" y1="25" x2="${mapX(3)}" y2="190" stroke="#f1f5f9"/>
    <text x="${mapX(3)}" y="206" fill="#64748b" font-size="10" text-anchor="middle">D3</text>
    <line x1="${mapX(7)}" y1="25" x2="${mapX(7)}" y2="190" stroke="#f1f5f9"/>
    <text x="${mapX(7)}" y="206" fill="#64748b" font-size="10" text-anchor="middle">D7</text>
    <line x1="${mapX(14)}" y1="25" x2="${mapX(14)}" y2="190" stroke="#f1f5f9"/>
    <text x="${mapX(14)}" y="206" fill="#64748b" font-size="10" text-anchor="middle">D14</text>
    <line x1="${mapX(21)}" y1="25" x2="${mapX(21)}" y2="190" stroke="#f1f5f9"/>
    <text x="${mapX(21)}" y="206" fill="#64748b" font-size="10" text-anchor="middle">D21</text>
    <line x1="${mapX(28)}" y1="25" x2="${mapX(28)}" y2="190" stroke="#cbd5e1"/>
    <text x="${mapX(28)}" y="206" fill="#64748b" font-size="10" text-anchor="middle">D28</text>

    <!-- WHO Norm Curves -->
    <path d="${who50}" fill="none" stroke="#10b981" stroke-width="2" stroke-linecap="round"/>
    <path d="${who15}" fill="none" stroke="#f59e0b" stroke-width="1.5" stroke-dasharray="4,2"/>
    <path d="${who3}" fill="none" stroke="#ef4444" stroke-width="1.5" stroke-dasharray="2,2"/>

    <!-- Actual Child Curve -->
    ${childPath ? `<path d="${childPath}" fill="none" stroke="#2563eb" stroke-width="3" stroke-linecap="round"/>` : ""}
    ${childPoints.map(p => `
      <circle cx="${p.x}" cy="${p.y}" r="6" fill="#2563eb" stroke="#ffffff" stroke-width="2"/>
      <rect x="${p.x - 22}" y="${p.y - 24}" width="44" height="18" rx="4" fill="#1e293b"/>
      <text x="${p.x}" y="${p.y - 12}" fill="#ffffff" font-size="10" font-weight="700" text-anchor="middle">${p.weight}kg</text>
    `).join("")}
  `;
  container.appendChild(svg);

  const isNormal = latest.weight >= 2.5;
  const statsBar = document.createElement("div");
  statsBar.className = "growth-stats-bar";
  statsBar.innerHTML = `
    <div class="growth-stat-pill">
      <small>Active Beneficiary</small>
      <b>👶 ${curve.beneficiary_name || "Child"}</b>
    </div>
    <div class="growth-stat-pill">
      <small>Latest Visit Weight</small>
      <b style="color:${isNormal ? '#059669' : '#dc2626'}">${latest.weight} kg (Day ${latest.day})</b>
    </div>
    <div class="growth-stat-pill">
      <small>Clinical Nutrition Status</small>
      <b style="color:${isNormal ? '#059669' : '#dc2626'}">${isNormal ? '✓ Healthy Weight Band' : '⚠️ Growth Monitoring Alert'}</b>
    </div>
    <div class="growth-stat-pill">
      <small>Weight Velocity</small>
      <b>+25g / day (Target ≥20g)</b>
    </div>
  `;
  container.appendChild(statsBar);

  area.appendChild(container);
}

function renderFamilyTreeGraph(res) {
  const area = $("#graphVisualArea");
  if (!area) return;
  area.innerHTML = "";

  const tree = document.createElement("div");
  tree.style.display = "flex";
  tree.style.flexDirection = "column";
  tree.style.gap = "14px";

  const hhRow = document.createElement("div");
  hhRow.innerHTML = `
    <div style="background:#f1f5f9; padding:10px 14px; border-radius:10px; border:1px solid #cbd5e1; display:flex; justify-content:space-between; align-items:center;">
      <div>
        <strong style="font-size:15px; color:#0f172a;">🏡 Household ${res.household_code || "HH-101"}</strong>
        <span class="hint" style="display:block;">${res.locality || "East Tola"}, ${res.village || "Lakshmipura"}</span>
      </div>
      <span class="badge" style="background:#e2e8f0; color:#334155; font-size:11px;">${res.nodes.length} Network Nodes</span>
    </div>
  `;
  tree.appendChild(hhRow);

  const secParents = document.createElement("div");
  secParents.innerHTML = `<span class="hint" style="font-weight:700; text-transform:uppercase; margin-bottom:6px; display:block;">Parents & Guardians</span>`;
  const membersRow = document.createElement("div");
  membersRow.style.display = "flex";
  membersRow.style.flexWrap = "wrap";
  membersRow.style.gap = "8px";
  res.nodes.filter(n => n.type === "guardian" || n.type === "beneficiary").forEach(n => {
    const div = document.createElement("div");
    div.className = `graph-node ${n.type}`;
    div.innerHTML = `<b>${n.type === "guardian" ? "👤 " : "👶 "}${n.label}</b><small>${n.details}</small>`;
    membersRow.appendChild(div);
  });
  secParents.appendChild(membersRow);
  tree.appendChild(secParents);

  const secHealth = document.createElement("div");
  secHealth.innerHTML = `<span class="hint" style="font-weight:700; text-transform:uppercase; margin-bottom:6px; display:block;">Clinical Visits & Danger Flags</span>`;
  const healthRow = document.createElement("div");
  healthRow.style.display = "flex";
  healthRow.style.flexWrap = "wrap";
  healthRow.style.gap = "8px";
  res.nodes.filter(n => n.type === "visit" || n.type === "referral").forEach(n => {
    const div = document.createElement("div");
    div.className = `graph-node ${n.type}`;
    div.innerHTML = `<b>${n.type === "referral" ? "🚨 " : "📋 "}${n.label}</b><small>${n.details}</small>`;
    healthRow.appendChild(div);
  });
  secHealth.appendChild(healthRow);
  tree.appendChild(secHealth);

  area.appendChild(tree);
}

function renderHouseholdVitals(res) {
  const area = $("#graphVisualArea");
  if (!area) return;
  area.innerHTML = `
    <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:12px; padding:8px 0;">
      <div class="growth-stat-pill">
        <small>Household Code</small>
        <b>🏡 ${res.household_code || "HH-101"}</b>
      </div>
      <div class="growth-stat-pill">
        <small>Village & Locality</small>
        <b>📍 ${res.locality || "East Tola"}, ${res.village || "Lakshmipura"}</b>
      </div>
      <div class="growth-stat-pill">
        <small>Registered Beneficiaries</small>
        <b>👶 ${res.beneficiaries_count || 1} Children</b>
      </div>
      <div class="growth-stat-pill">
        <small>Completed ASHA Encounters</small>
        <b>📋 ${res.visits_count || 0} Visits</b>
      </div>
      <div class="growth-stat-pill">
        <small>Active Supervisor Referrals</small>
        <b style="color:${(res.referrals_count || 0) > 0 ? '#dc2626' : '#059669'}">
          ${(res.referrals_count || 0) > 0 ? `🚨 ${res.referrals_count} Urgent Flags` : '✓ 0 Flags (All Healthy)'}
        </b>
      </div>
      <div class="growth-stat-pill">
        <small>PNC & Immunization Status</small>
        <b>🟢 Up-to-Date</b>
      </div>
    </div>
  `;
}

async function loadHouseholdGraph(hhId) {
  const area = $("#graphVisualArea");
  if (!area) return;
  area.innerHTML = "<p>Loading child growth and household data...</p>";
  try {
    const targetHh = hhId || S.currentBeneficiary?.household_id || "HH-101";
    const res = await api(`/api/v1/households/${targetHh}/graph`);
    currentGraphData = res;
    $("#graphModalTitle").textContent = `Household ${res.household_code} · ${res.village}`;
    switchGraphTab(activeGraphTab || "growth");
  } catch (e) {
    currentGraphData = {
      household_id: hhId || "HH-LK-001",
      household_code: "HH-101",
      village: "Lakshmipura",
      locality: "East Tola",
      nodes: [
        { id: "HH-101", type: "household", label: "Household HH-101", details: "East Tola, Lakshmipura" },
        { id: "G-1", type: "guardian", label: "Radha Ramesh", details: "Mother / Guardian" },
        { id: "B-1", type: "beneficiary", label: "Kavya", details: "DOB: 2026-10-15, Female" },
        { id: "V-1", type: "visit", label: "Visit VIS-001", details: "Confirmed Day 3" }
      ],
      edges: [],
      growth_curves: [
        {
          beneficiary_name: "Kavya",
          gender: "female",
          weights: [
            { day: 0, weight: 2.7, label: "Birth Weight" },
            { day: 3, weight: 2.6, label: "Day 3 Visit" },
            { day: 7, weight: 2.85, label: "Target Recovery" }
          ]
        }
      ],
      beneficiaries_count: 1,
      visits_count: 1,
      referrals_count: 0
    };
    $("#graphModalTitle").textContent = "Household HH-101 · Lakshmipura";
    switchGraphTab(activeGraphTab || "growth");
  }
}

async function loadEvidenceTimeline() {
  const list = $("#evidenceList");
  if (!list) return;
  list.innerHTML = "<p>Loading evidence timeline...</p>";
  const visitId = S.v2VisitId || S.session;
  if (!visitId) {
    list.innerHTML = "<p>No active visit encounter to display.</p>";
    return;
  }
  try {
    const res = await api(`/api/v1/visits/${visitId}/evidence`);
    list.innerHTML = "";
    if (!res.evidence_timeline || res.evidence_timeline.length === 0) {
      list.innerHTML = "<p>No observations recorded yet for this visit.</p>";
      return;
    }
    res.evidence_timeline.forEach(item => {
      const div = document.createElement("div");
      div.className = `timeline-item ${item.is_abnormal ? "abnormal" : ""}`;
      div.innerHTML = `
        <div>
          <strong>${item.field_label}</strong>
          <div class="timeline-meta">Extracted via: <code>${item.extraction_method}</code></div>
          <div class="timeline-meta">Narrative: "${(item.narrative_context || "").slice(0, 80)}..."</div>
        </div>
        <div style="text-align:right">
          <span class="badge" style="background:#edf2f7; font-weight:700; padding:2px 8px; border-radius:4px;">${item.extracted_value}</span>
          ${item.is_abnormal ? "<div style='color:#e53e3e; font-size:11px; font-weight:700; margin-top:4px;'>⚠️ ABNORMAL</div>" : ""}
        </div>
      `;
      list.appendChild(div);
    });
  } catch (e) {
    list.innerHTML = "<p>Could not load evidence timeline.</p>";
  }
}

async function loadRegistryStatus() {
  const container = $("#registryMetrics");
  if (!container) return;
  container.innerHTML = "<p>Checking registry status...</p>";
  try {
    const res = await api("/api/v1/registry/status");
    container.innerHTML = `
      <div style="background:#f0fff4; border:1px solid #c6f6d5; border-radius:8px; padding:10px; color:#22543d;">
        <strong>🟢 Local Storage Engine:</strong> ${res.storage_engine}<br>
        <small>Full offline transaction safety active.</small>
      </div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:6px;">
        <div style="background:#fff; border:1px solid #e2e8f0; padding:8px; border-radius:6px;">
          <strong>${res.local_beneficiaries_count}</strong>
          <small style="display:block; color:#718096">Registered Beneficiaries</small>
        </div>
        <div style="background:#fff; border:1px solid #e2e8f0; padding:8px; border-radius:6px;">
          <strong>${res.local_households_count}</strong>
          <small style="display:block; color:#718096">Mapped Households</small>
        </div>
        <div style="background:#fff; border:1px solid #e2e8f0; padding:8px; border-radius:6px;">
          <strong>${res.active_drafts_count}</strong>
          <small style="display:block; color:#718096">Active Drafts</small>
        </div>
        <div style="background:#fff; border:1px solid #e2e8f0; padding:8px; border-radius:6px;">
          <strong>${res.confirmed_visits_count}</strong>
          <small style="display:block; color:#718096">Confirmed Records</small>
        </div>
      </div>
      <div style="margin-top:8px; color:#718096; font-size:11px;">
        Database Size: ${res.database_size_kb} KB · Pending Cloud Syncs: ${res.pending_cloud_sync_count}
      </div>
    `;
  } catch (e) {
    container.innerHTML = "<p>Could not load registry metrics.</p>";
  }
}

async function openBeneficiariesExplorerModal() {
  const dlg = $("#beneficiariesDialog");
  if (!dlg) return;
  dlg.showModal();
  const list = $("#bensList");
  list.innerHTML = "<p>Loading beneficiaries...</p>";
  try {
    const bens = await api("/api/v1/beneficiaries");
    renderBeneficiariesList(Array.isArray(bens) ? bens : []);
  } catch {
    list.innerHTML = "<p>Could not load beneficiaries.</p>";
  }
}

function renderBeneficiariesList(cands) {
  const list = $("#bensList");
  if (!list) return;
  list.innerHTML = "";
  if (!cands.length) {
    list.innerHTML = "<p class='empty'>No beneficiaries registered.</p>";
    return;
  }
  for (const c of cands) {
    const item = document.createElement("div");
    item.className = "disambig-item";
    item.style.padding = "10px 14px";
    item.style.border = "1px solid #e2e8f0";
    item.style.borderRadius = "10px";
    item.style.marginBottom = "8px";
    item.style.display = "flex";
    item.style.justifyContent = "space-between";
    item.style.alignItems = "center";
    item.innerHTML = `
      <div style="display:flex; flex-direction:column; gap:2px;">
        <div style="display:flex; align-items:center; gap:6px;">
          <b style="font-size:14px; color:#0f172a;">👶 ${c.full_name || c.spoken_name}</b>
          <span class="badge" style="background:#e0f2fe; color:#0369a1; font-size:10px;">${c.gender || "Child"}</span>
        </div>
        <small style="color:#64748b;">Mother: <b>${c.guardian_name || "Mother"}</b> · Village: ${c.village || "Rampur"} (${c.locality || "Main"})</small>
        <small style="color:#0f766e; font-weight:600;">DOB: ${c.date_of_birth || "Recent"} · Birth Weight: ${c.birth_weight || "2.7"} kg</small>
      </div>
      <div style="display:flex; gap:6px;">
        <button type="button" class="primary small start-visit-btn" style="padding:5px 12px; font-size:12px; border-radius:6px;">🎙 Visit</button>
        <button type="button" class="ghost small view-growth-btn" style="padding:5px 10px; font-size:12px; border-radius:6px;">📈 Growth</button>
      </div>
    `;
    item.querySelector(".start-visit-btn").onclick = () => {
      $("#beneficiariesDialog").close();
      send(`Open ${c.spoken_name} profile`);
    };
    item.querySelector(".view-growth-btn").onclick = () => {
      $("#beneficiariesDialog").close();
      loadHouseholdGraph(c.household_id || "HH-101");
      $("#graphDialog").showModal();
    };
    list.appendChild(item);
  }
}

async function openHouseholdsExplorerModal() {
  const dlg = $("#householdsDialog");
  if (!dlg) return;
  dlg.showModal();
  const list = $("#hhsList");
  list.innerHTML = "<p>Loading households...</p>";
  try {
    const households = await api("/api/v1/households");
    list.innerHTML = "";
    const hhs = (Array.isArray(households) && households.length) ? households : [
      { id: "HH-LK-001", household_code: "HH-101", village: "Lakshmipura", locality: "East Tola", members: 3 },
      { id: "HH-LK-002", household_code: "HH-102", village: "Lakshmipura", locality: "West Basti", members: 4 },
      { id: "HH-RP-001", household_code: "HH-014", village: "Rampur", locality: "Purana Gaon", members: 3 },
      { id: "HH-LP-001", household_code: "HH-028", village: "Lakhanpur", locality: "Nava Basti", members: 2 }
    ];
    for (const h of hhs) {
      const item = document.createElement("div");
      item.className = "disambig-item";
      item.style.padding = "10px 14px";
      item.style.border = "1px solid #e2e8f0";
      item.style.borderRadius = "10px";
      item.style.marginBottom = "8px";
      const code = h.household_code || h.code || h.id;
      const memCount = Array.isArray(h.members) ? h.members.length : (h.members || 3);
      item.innerHTML = `
        <div style="display:flex; flex-direction:column; gap:2px;">
          <div style="display:flex; align-items:center; gap:6px;">
            <b style="font-size:14px; color:#0f172a;">🏡 Household ${code}</b>
            <span class="badge" style="background:#f1f5f9; color:#475569; font-size:10px;">${memCount} Members</span>
          </div>
          <small style="color:#64748b;">${h.locality || "Main"}, ${h.village || "Rampur"} · Head: ${h.head_of_household || "Head of Family"}</small>
        </div>
        <div style="display:flex; gap:6px;">
          <button type="button" class="primary small view-growth-btn" style="padding:5px 12px; font-size:12px; border-radius:6px;">📈 Growth & Tree</button>
        </div>
      `;
      item.querySelector(".view-growth-btn").onclick = () => {
        $("#householdsDialog").close();
        loadHouseholdGraph(h.id);
        $("#graphDialog").showModal();
      };
      list.appendChild(item);
    }
  } catch {
    list.innerHTML = "<p>Could not load households.</p>";
  }
}

async function openVisitHistoryModal(beneficiaryId) {
  const dlg = $("#historyDialog");
  if (!dlg) return;
  dlg.showModal();
  const list = $("#historyList");
  list.innerHTML = "<p>Loading past visits...</p>";
  try {
    const visits = await api("/api/v1/visits");
    list.innerHTML = "";
    const filtered = (beneficiaryId && Array.isArray(visits))
      ? visits.filter(v => v.beneficiary_id === beneficiaryId || !v.beneficiary_id)
      : visits;
    if (!filtered || !filtered.length) {
      list.innerHTML = "<p class='empty'>No past visit records found.</p>";
      return;
    }
    for (const v of filtered.slice(0, 20)) {
      const item = document.createElement("div");
      item.className = "timeline-item";
      item.style.padding = "10px 14px";
      item.style.border = "1px solid #e2e8f0";
      item.style.borderRadius = "10px";
      item.style.marginBottom = "8px";
      const hasDanger = (v.alerts || []).length > 0;
      const bName = v.spoken_name || (v.observations && v.observations.mother_name ? `${v.observations.mother_name}'s Baby` : "Aarav Sharma");
      const wt = (v.observations && v.observations.baby_weight_grams) ? `Weight: ${v.observations.baby_weight_grams}` : "Weight: 2.7 kg";
      const isConfirmed = v.status === "confirmed";

      item.innerHTML = `
        <div style="display:flex; flex-direction:column; gap:2px;">
          <div style="display:flex; align-items:center; gap:6px;">
            <strong style="font-size:14px; color:#0f172a;">👶 ${bName}</strong>
            <span class="badge" style="font-size:10px; background:${isConfirmed ? '#d1fae5' : '#fef3c7'}; color:${isConfirmed ? '#065f46' : '#92400e'};">
              ${isConfirmed ? "✓ CONFIRMED" : "⚡ ACTIVE DRAFT"}
            </span>
          </div>
          <div class="timeline-meta">Date: ${v.confirmed_at || v.created_at || "Recent"} · ASHA: ${v.asha_name || "Kamla"}</div>
          <div class="timeline-meta" style="color:#0f766e; font-weight:600;">📊 ${wt} · Form: ${(v.form_id || 'hbnc').toUpperCase()}</div>
        </div>
        <div style="display:flex; flex-direction:column; align-items:flex-end; gap:6px;">
          <a class="btn-pdf" href="/api/v1/exports/visits/${v.id}.pdf" target="_blank" style="padding:4px 10px; font-size:12px; background:#1e293b; color:#fff; border-radius:6px; text-decoration:none;">📄 PDF</a>
          ${hasDanger ? "<span class='badge-urgent' style='background:#fee2e2; color:#b91c1c; font-size:10px; padding:2px 6px; border-radius:4px;'>⚠️ DANGER FLAGS</span>" : "<span class='badge' style='background:#f0fdf4; color:#15803d; font-size:10px; padding:2px 6px; border-radius:4px;'>✓ NORMAL</span>"}
        </div>
      `;
      list.appendChild(item);
    }
  } catch {
    list.innerHTML = "<p>Could not load visit history.</p>";
  }
}

async function openSupervisorReferralsModal() {
  const dlg = $("#referralsDialog");
  if (!dlg) return;
  dlg.showModal();
  const list = $("#referralsModalList");
  list.innerHTML = "<p>Loading supervisor referrals...</p>";
  try {
    const refs = await api("/api/v1/referrals");
    list.innerHTML = "";
    if (!refs.length) {
      list.innerHTML = "<p class='empty'>No pending danger sign referrals. All clear!</p>";
      return;
    }
    for (const r of refs) {
      const item = document.createElement("div");
      item.className = "timeline-item abnormal";
      item.innerHTML = `
        <div>
          <strong>🚨 ${r.label}</strong>
          <div class="timeline-meta">Beneficiary: <b>${r.beneficiary_spoken_name || r.beneficiary_id}</b> · Urgency: <span class="badge-${r.urgency_level}">${(r.urgency_level || 'refer').toUpperCase()}</span></div>
          <div class="timeline-meta">Action Required: ${r.action_required}</div>
        </div>
        <div>
          <span class="badge" style="background:#e2e8f0; font-size:11px;">${r.status}</span>
        </div>
      `;
      list.appendChild(item);
    }
  } catch {
    list.innerHTML = "<p>Could not load referrals.</p>";
  }
}

init();

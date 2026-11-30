"""BoloBharo web server (Python standard library only).

GET  /                ASHA voice app (static/index.html)
GET  /anm             ANM supervisor dashboard
GET  /api/form        form config for the UI
GET  /api/languages   22 scheduled languages + English, with what works for each
POST /api/session     start a visit conversation {asha, lang}
POST /api/turn        one utterance {session, text, lang?} -> spoken reply
POST /api/stt         optional server speech-to-text (raw audio body, ?lang=)
POST /api/tts         optional server text-to-speech {text, lang}
GET  /api/records     saved visits + stats
POST /api/reset       clear demo records
"""
import hashlib
import json
import os
import threading
from collections import Counter
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
_env_file = os.path.join(ROOT, ".env")
if os.path.exists(_env_file):
    with open(_env_file, encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip("'").strip('"'))

import services
from engine import Engine, Session
FORM = os.environ.get("BOLOBHARO_FORM", "hbnc")
DATA = os.path.join(ROOT, "data", "records.json")
CAN = services.available()
ENGINE = Engine.load(os.path.join(ROOT, "forms", f"{FORM}.json"), os.path.join(ROOT, "languages.json"),
                     translator=services.translate if CAN["translate"] else None)
services.LANG_NAMES.update({c: l["name"] for c, l in ENGINE.langs.items()})
LOCK = threading.Lock()
SESSIONS = {}
MAX_SESSIONS = 500
TTS_DIR = os.path.join(ROOT, "data", "tts")
TTS_INFLIGHT, TTS_LOCK = {}, threading.Lock()


def synth(text, lang):
    """Speech for (text, lang): from the disk cache, or generated once even if asked for twice at the same time.
    Cached audio means each prompt is paid for (Sarvam) or computed (Piper) only once, across restarts."""
    route_now = services.tts_route(lang, ENGINE.langs.get(lang, {}).get("tts", False)) or "none"
    name = hashlib.sha1(f"{route_now}|{lang}|{text}".encode()).hexdigest()
    path = os.path.join(TTS_DIR, name + ".wav")
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read(), route_now
    with TTS_LOCK:
        ev, owner = TTS_INFLIGHT.get(name), False
        if ev is None:
            ev, owner = threading.Event(), True
            TTS_INFLIGHT[name] = ev
    if not owner:
        ev.wait(40)
        return (open(path, "rb").read(), route_now) if os.path.exists(path) else (None, None)
    try:
        wav, route = services.tts(text, lang, ENGINE.langs.get(lang, {}).get("tts", False))
        if wav:
            os.makedirs(TTS_DIR, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(wav)
            os.replace(tmp, path)
        return wav, route
    finally:
        ev.set()
        with TTS_LOCK:
            TTS_INFLIGHT.pop(name, None)


def prewarm(session):
    """Generate the visit's fixed prompts in the background, so they play instantly later."""
    if not CAN["tts"]:
        return
    lang = session.say("greeting")["voice_lang"]
    def run():
        for text in session.prompt_texts():
            try:
                synth(text, lang)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


def load_records():
    try:
        with open(DATA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


RECORDS = load_records()


def save_records():
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(RECORDS, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA)


def stats():
    total = len(RECORDS)
    zero = sum(1 for r in RECORDS if r.get("zero_edit"))
    langs = Counter(r.get("lang_native") or r.get("lang") or "हिन्दी" for r in RECORDS)
    refer = lambda r: any(a.get("level", "refer") != "counsel" for a in r.get("alerts", []))
    return {"total": total, "alerts": sum(1 for r in RECORDS if refer(r)),
            "zero_edit_rate": round(100 * zero / total) if total else None, "languages": dict(langs),
            "records": sorted(RECORDS, key=lambda r: r["saved_at"], reverse=True)}


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".css": "text/css", ".html": "text/html; charset=utf-8"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.join(ROOT, "static"), **kwargs)

    def log_message(self, fmt, *args):
        if "/api/records" not in (args[0] if args else ""):
            super().log_message(fmt, *args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_speech(self, text, lang):
        """WAV audio for a reply (cached), or 204 when no server voice exists for the language."""
        wav, route = synth(text, lang)
        if not wav:
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(wav)))
        self.send_header("X-Voice", route)
        self.end_headers()
        self.wfile.write(wav)

    def read_body(self, limit):
        n = int(self.headers.get("Content-Length") or 0)
        return None if n > limit else self.rfile.read(n)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/form":
            return self.send_json(ENGINE.public())
        if path == "/api/languages":
            return self.send_json({"languages": ENGINE.languages_public(CAN["stt"], services.tts_route, CAN["translate"]),
                                   "services": CAN, "commands": ENGINE_COMMANDS})
        if path == "/api/records":
            with LOCK:
                return self.send_json(stats())
        if path in ("/anm", "/anm/"):
            self.path = "/anm.html"
        return super().do_GET()

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == "/api/stt":
            audio = self.read_body(4_000_000)
            if not audio:
                return self.send_json({"error": "no audio"}, 400)
            lang = parse_qs(url.query).get("lang", ["unknown"])[0]
            try:
                text, detected = services.stt(audio, self.headers.get("Content-Type", "audio/webm"), lang)
            except Exception as err:
                return self.send_json({"error": f"speech service failed: {err}"}, 502)
            return self.send_json({"transcript": text, "lang": detected})
        raw = self.read_body(64_000)
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return self.send_json({"error": "bad request"}, 400)
        if url.path == "/api/tts":
            return self.send_speech(str(body.get("text", ""))[:1500], str(body.get("lang", "hi-IN")))
        with LOCK:
            if url.path == "/api/session":
                if len(SESSIONS) >= MAX_SESSIONS:
                    SESSIONS.pop(next(iter(SESSIONS)))
                s = Session(ENGINE, str(body.get("asha") or "ASHA")[:60], str(body.get("lang") or "hi-IN"))
                SESSIONS[s.id] = s
                prewarm(s)
                return self.send_json({"session": s.id, "lang": s.lang, "ack": s.say("ack")["say"], **s.greeting()})
            if url.path == "/api/turn":
                s = SESSIONS.get(body.get("session"))
                if not s:
                    return self.send_json({"error": "session expired, start a new visit"}, 404)
                reply = s.turn(str(body.get("text", "")), body.get("lang"))
                if reply.get("record"):
                    RECORDS.append(reply["record"])
                    save_records()
                return self.send_json(reply)
            if url.path == "/api/reset":
                RECORDS.clear()
                save_records()
                return self.send_json({"ok": True})
        return self.send_json({"error": "not found"}, 404)


with open(os.path.join(ROOT, "languages.json"), encoding="utf-8") as _f:
    ENGINE_COMMANDS = json.load(_f).get("commands", {})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"BoloBharo on http://localhost:{port}  (ANM dashboard: /anm)  "
          f"cloud speech: {'on' if CAN['stt'] else 'off'}  translation: {'on' if CAN['translate'] else 'off'}  "
          f"LLM assist: {'on' if ENGINE.llm_key else 'off'}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()

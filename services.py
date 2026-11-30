"""Speech and translation services.

Offline, no key:
  espeak-ng       -> server text-to-speech for most Indian languages (installed in the
                     Docker image), so replies are always audible even when the browser
                     has no voice for the language.
Optional keys:
  SARVAM_API_KEY  -> speech-to-text for all 22 scheduled languages (saaras:v4, auto language
                     detection), translation for all 22 (sarvam-translate:v1), and natural
                     text-to-speech for 11 languages (bulbul:v3).
  GEMINI_API_KEY  -> translation fallback when no Sarvam key is set.
"""
import base64
import io
import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
import uuid
import wave

try:  # natural offline voices; installed in the Docker image
    from piper import PiperVoice, SynthesisConfig
except ImportError:
    PiperVoice = SynthesisConfig = None

from engine import gemini

# Load .env file automatically
_env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_file):
    try:
        with open(_env_file, "r", encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _k, _v = _line.split("=", 1)
                    _k, _v = _k.strip(), _v.strip().strip("'").strip('"')
                    if _k and _k not in os.environ:
                        os.environ[_k] = _v
    except Exception:
        pass

SARVAM = "https://api.sarvam.ai"
SARVAM_KEY = os.environ.get("SARVAM_API_KEY", "").strip()
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
STT_MODEL = os.environ.get("SARVAM_STT_MODEL", "saaras:v4")
TTS_MODEL = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3")
# Female, "gentle & soothing" bulbul:v3 speaker; slightly slow for clarity.
TTS_SPEAKER = os.environ.get("SARVAM_TTS_SPEAKER", "roopa")
TTS_PACE = float(os.environ.get("SARVAM_TTS_PACE", "0.9"))

LANG_NAMES = {}  # filled by the server from languages.json for Gemini prompts


def _post(path, body, headers, timeout=20):
    req = urllib.request.Request(SARVAM + path, data=body, headers={"api-subscription-key": SARVAM_KEY, **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def stt(audio, mime="audio/webm", lang="unknown"):
    """Transcribe a short clip (< 30 s). Returns (transcript, detected_language_code)."""
    if not SARVAM_KEY:
        return None, None
    boundary = uuid.uuid4().hex
    fields = {"model": STT_MODEL, "mode": "transcribe", "language_code": lang or "unknown"}
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    ext = "ogg" if "ogg" in mime else "mp4" if "mp4" in mime else "wav" if "wav" in mime else "webm"
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip.{ext}"\r\n'
             f"Content-Type: {mime.split(';')[0]}\r\n\r\n").encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    data = _post("/speech-to-text", body, {"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=30)
    return (data.get("transcript") or "").strip(), data.get("language_code")


PIPER_DIR = os.environ.get("PIPER_VOICES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices"))
# Female neural voices (Piper, run on CPU). Devanagari languages without their own voice use
# the Hindi voice, which reads their script far more naturally than espeak.
PIPER_VOICE = {"hi": "hi_IN-priyamvada-medium", "te": "te_IN-maya-medium", "ml": "ml_IN-meera-medium",
               "mr": "hi_IN-priyamvada-medium", "ne": "hi_IN-priyamvada-medium", "kok": "hi_IN-priyamvada-medium",
               "mai": "hi_IN-priyamvada-medium", "sa": "hi_IN-priyamvada-medium", "brx": "hi_IN-priyamvada-medium",
               "doi": "hi_IN-priyamvada-medium"}
_piper, _piper_lock = {}, threading.Lock()


def _piper_model(code):
    name = PIPER_VOICE.get(code.split("-")[0])
    path = name and os.path.join(PIPER_DIR, name + ".onnx")
    return path if PiperVoice and path and os.path.exists(path) else None


def _piper_wav(text, code):
    path = _piper_model(code)
    with _piper_lock:  # one synthesis at a time keeps CPU use predictable
        voice = _piper.get(path) or _piper.setdefault(path, PiperVoice.load(path))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            voice.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.1))
    return buf.getvalue()


ESPEAK = shutil.which("espeak-ng") or shutil.which("espeak")
# Our language code prefix -> espeak-ng voice. Languages without their own espeak voice
# borrow the closest one by script (Maithili/Sanskrit/Bodo/Dogri read with Hindi rules).
ESPEAK_VOICE = {"hi": "hi", "en": "en-us", "bn": "bn", "mr": "mr", "te": "te", "ta": "ta", "gu": "gu",
                "ur": "ur", "kn": "kn", "od": "or", "ml": "ml", "pa": "pa", "as": "as", "ne": "ne",
                "sd": "sd", "kok": "kok", "mai": "hi", "sa": "hi", "brx": "hi", "doi": "hi", "ks": "ur"}


def _espeak_langs():
    if not ESPEAK:
        return set()
    try:
        out = subprocess.run([ESPEAK, "--voices"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {parts[1] for parts in (line.split() for line in out.splitlines()[1:]) if len(parts) > 1}


ESPEAK_LANGS = _espeak_langs()


SARVAM_DIRECT_LANGS = {
    "hi-IN", "en-IN", "bn-IN", "ta-IN", "te-IN", "kn-IN",
    "mr-IN", "gu-IN", "ml-IN", "pa-IN", "od-IN"
}
SARVAM_FALLBACK_LANGS = {
    "as-IN": "bn-IN", "mai-IN": "hi-IN", "ne-IN": "hi-IN", "kok-IN": "mr-IN",
    "doi-IN": "hi-IN", "brx-IN": "hi-IN", "sa-IN": "hi-IN", "sat-IN": "hi-IN",
    "ur-IN": "hi-IN", "ks-IN": "hi-IN", "sd-IN": "hi-IN", "mni-IN": "en-IN"
}


def tts_route(code, sarvam_supported=True):
    """Best server voice for a language: 'sarvam', 'espeak', or None."""
    if SARVAM_KEY and sarvam_supported:
        return "sarvam"
    if _piper_model(code):
        return "piper"
    voice = ESPEAK_VOICE.get(code.split("-")[0])
    return "espeak" if voice and voice in ESPEAK_LANGS else None


def _espeak(text, code):
    voice = ESPEAK_VOICE[code.split("-")[0]]
    # Text goes in on stdin, so it can never be read as a command-line option.
    r = subprocess.run([ESPEAK, "-v", voice + "+f3", "-s", "135", "-a", "170", "-g", "6", "--stdin", "--stdout"],
                       input=text[:1500].encode("utf-8"), capture_output=True, timeout=20)
    return r.stdout if r.returncode == 0 and len(r.stdout) > 100 else None


def tts(text, code, sarvam_supported=True):
    """Spoken audio for text in a language. Returns (wav_bytes, route) or (None, None)."""
    if not text:
        return None, None
    route = tts_route(code, sarvam_supported)
    if route == "sarvam":
        try:
            target_code = code if code in SARVAM_DIRECT_LANGS else SARVAM_FALLBACK_LANGS.get(code, "hi-IN")
            body = json.dumps({"text": text[:2400], "language_code": target_code, "model": TTS_MODEL,
                               "speaker": TTS_SPEAKER, "pace": TTS_PACE, "temperature": 0.45,
                               "enable_preprocessing": True}).encode()
            audio = "".join(_post("/text-to-speech", body, {"Content-Type": "application/json"}).get("audios") or [])
            if audio:
                return base64.b64decode(audio), "sarvam"
        except Exception:
            pass  # fall back to the offline voices below
        route = tts_route(code, False)
    if route == "piper":
        try:
            return _piper_wav(text, code), "piper"
        except Exception:
            route = "espeak" if ESPEAK_VOICE.get(code.split("-")[0]) in ESPEAK_LANGS else None
    if route == "espeak":
        try:
            wav = _espeak(text, code)
            if wav:
                return wav, "espeak"
        except (OSError, subprocess.SubprocessError):
            pass
    return None, None


def translate(text, source, target):
    """Translate between any of the 22 languages + English. Returns None if unavailable."""
    if SARVAM_KEY:
        body = json.dumps({"input": text[:1900], "source_language_code": source, "target_language_code": target,
                           "model": "sarvam-translate:v1"}).encode()
        for path in ("/translate", "/v1/text/translate"):
            try:
                return _post(path, body, {"Content-Type": "application/json"}).get("translated_text")
            except urllib.error.HTTPError as err:
                if err.code != 404:
                    raise
    if GEMINI_KEY:
        name = LANG_NAMES.get(target, target)
        return gemini(f"Translate into {name} as spoken by a rural health worker. "
                      f"Return only the translation, keep numbers as digits.\n\n{text}", GEMINI_KEY, GEMINI_MODEL).strip()
    return None


def available():
    return {"stt": bool(SARVAM_KEY), "tts": bool(SARVAM_KEY or ESPEAK_LANGS or _piper_model("hi")),
            "tts_natural": sorted({c for c in PIPER_VOICE if _piper_model(c)}),
            "tts_offline": sorted(ESPEAK_LANGS & set(ESPEAK_VOICE.values())),
            "translate": bool(SARVAM_KEY or GEMINI_KEY)}

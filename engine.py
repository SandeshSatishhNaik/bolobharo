"""BoloBharo engine: spoken visit note -> form fields -> rules -> spoken confirmation.

Language-neutral by design:
- languages.json holds shared word lists (yes/no/negation/units/numbers) for many
  Indian languages and scripts, plus UI strings.
- forms/<form>.json holds the form: fields, multilingual keywords, danger-sign
  rules, registers, and prompts per language ("i18n").

Extraction is deterministic first and works across scripts. Languages without a
prompt pack are bridged through an optional translator (Sarvam or Gemini) that the
server injects; without one they fall back to a related language. If GEMINI_API_KEY
is set, an LLM only fills fields the parser missed. Danger-sign rules are plain code.
"""
import datetime as dt
import json
import os
import re
import unicodedata
import urllib.request
import uuid

NUKTA = {ord(c): None for c in "़়਼઼଼಼"}
ARABIC_MARKS = re.compile("[ً-ٰٟ]")
PUNCT_RE = re.compile(r"([,।॥|;!?،۔؟])")
PUNCT = {",", "।", "॥", "|", ";", "!", "?", ".", "،", "۔", "؟"}


def normalize(text):
    """Lowercase, drop nukta and Arabic short vowels, unify a few variants, any-script digits -> ASCII."""
    t = unicodedata.normalize("NFD", str(text).lower()).translate(NUKTA)
    t = ARABIC_MARKS.sub("", t)
    t = unicodedata.normalize("NFC", t).replace("ँ", "ं").replace("ي", "ی").replace("ك", "ک")
    return "".join(str(unicodedata.decimal(c)) if not c.isascii() and c.isdecimal() else c for c in t)


def match(word, key):
    """Exact, or prefix for stems (handles inflection like पनिയില്ല, సునీతకు)."""
    return word == key or (len(key) >= (4 if key.isascii() else 3) and word.startswith(key))


IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def now_iso():
    return dt.datetime.now(IST).isoformat(timespec="seconds")


def _alt(words):
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


class Engine:
    def __init__(self, form, langs, translator=None):
        self.form, self.translator = form, translator
        self.fields = form["fields"]
        self.order = list(self.fields)
        self.required = [f for f in self.order if self.fields[f].get("required")]
        self.i18n = form.get("i18n", {})
        self.langs = {l["code"]: l for l in langs["languages"]}
        self.ui = langs.get("ui", {})
        w = {k: v for k, v in langs["words"].items()}
        n = lambda xs: [normalize(x) for x in xs]
        self.YES, self.NO, self.NEG = set(n(w["yes"])), set(n(w["no"])), set(n(w["neg"]))
        self.NEG_BEFORE, self.NEG_SUFFIX = set(n(w["neg_before"])), n(w["neg_suffix"])
        self.DONE, self.ALL_OK, self.UNDO = n(w.get("done", [])), n(w.get("all_ok", [])), n(w.get("undo", []))
        self.SUBJ = {"mother": n(w.get("mother", [])), "baby": n(w.get("baby", []))}
        self.groups = form.get("groups", [])
        self.STOP, self.TEMP = set(n(w["stop"])), set(n(w["temp"]))
        self.DAY, self.WEEK, self.KILO, self.GRAM = n(w["day"]), n(w["week"]), n(w["kilo"]), n(w["gram"])
        self.HUNDRED = n(w["hundred"])
        self.NUMS = {normalize(k): v for k, v in w["numbers"].items()}
        self.ORD = {normalize(k): v for k, v in w["ordinals"].items()}
        self.UNITS = self.DAY + self.WEEK + self.KILO + self.GRAM + self.HUNDRED + list(self.TEMP)
        kilo, gram, day, week = _alt(self.KILO), _alt(self.GRAM), _alt(self.DAY), _alt(self.WEEK)
        self.re_kg = re.compile(rf"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:{kilo})\S*"
                                rf"(?:\s*(\d{{1,3}})(?!\d)(?!\s*(?:{day}))\s*((?:{gram})\S*)?)?")
        self.re_g = re.compile(rf"(?<![\d.])(\d{{3,4}})\s*(?:{gram})")
        self.re_days = re.compile(rf"(?<![\d.])(\d{{1,2}})\s*(?:{day})")
        self.re_day_first = re.compile(r"\bday\s*(\d{1,2})\b")
        self.re_weeks = re.compile(rf"(?<![\d.])(\d{{1,2}})\s*(?:{week})")
        self.re_hundred = re.compile(rf"(\d+)\s+(?:{_alt(self.HUNDRED)})")
        # "दो किलो सौ ग्राम": a bare "hundred" with no number before it means one hundred.
        self.re_hundred_bare = re.compile(rf"(?<!\S)(?:{_alt(self.HUNDRED)})(?!\S)")
        self.re_number = re.compile(r"(?<![\d.])(\d{1,4}(?:\.\d+)?)(?!\d)")
        self.re_possessive = re.compile(r"([a-zऀ-ॿ]+)\s+(?:ke|ki|ka|के|की|का)\s+"
                                        r"(?:ghar|घर|bachch|बच्च|baby|beta|beti|बेटा|बेटी)")
        self.re_english_name = re.compile(r"(?:visited|went to|at)\s+([a-z]+)|([a-z]+)'s\s+(?:baby|house|home|place)")
        self.people = [(normalize(a), p["name"]) for p in form.get("people", [])
                       for a in [p["name"], *p.get("aliases", [])]]
        self.people.sort(key=lambda x: -len(x[0]))
        # Speak a known name in the prompt language's own script (सुनीता, சுனிதா, سنیتا...).
        self.name_scripts = {}
        for p in form.get("people", []):
            for a in [p["name"], *p.get("aliases", [])]:
                self.name_scripts.setdefault(p["name"], {}).setdefault(script_of(a), a)
        self.lang_script = {code: script_of(p.get("greeting", "")) for code, p in self.i18n.items()}
        self.bools = {f: {k: n(s.get(k, [])) for k in ("topic", "yes", "no")}
                      for f, s in self.fields.items() if s["type"] == "bool"}
        self.confusables = [dict(c, heard=n(c["heard"]), meant_words=n(c["meant_words"]))
                            for c in form.get("confusables", [])]
        self.llm_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.llm_model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self._tr_cache = {}

    @classmethod
    def load(cls, form_path, langs_path, translator=None):
        with open(form_path, encoding="utf-8") as f, open(langs_path, encoding="utf-8") as g:
            return cls(json.load(f), json.load(g), translator)

    # ---------- languages ----------
    def lang(self, code):
        return code if code in self.langs else "hi-IN"

    def has_pack(self, code):
        return code in self.i18n

    def pack_for(self, code):
        """Prompt pack actually used for this language (itself, or its fallback)."""
        if code in self.i18n:
            return code
        fb = self.langs.get(code, {}).get("fallback", "en-IN")
        return fb if fb in self.i18n else "en-IN"

    def t(self, code, key, **kw):
        s = self.i18n.get(code, {}).get(key)
        return s.format(**kw) if s is not None and kw else s

    def translate(self, text, target, source="en-IN"):
        if not self.translator or not text or target == source:
            return None
        key = (text, source, target)
        if key not in self._tr_cache:
            try:
                self._tr_cache[key] = self.translator(text, source, target)
            except Exception:
                self._tr_cache[key] = None
        return self._tr_cache[key]

    def languages_public(self, server_stt=False, tts_route=None, translate=False):
        """tts_route(code, sarvam_supported) -> 'sarvam' | 'espeak' | None for the server voice."""
        out = []
        for code, l in self.langs.items():
            pack = self.has_pack(code)
            voice_code = code if pack or translate else self.pack_for(code)
            out.append({**l, "pack": pack, "prompts": "native" if pack or translate else self.pack_for(code),
                        "voice_in": bool(server_stt or l.get("browser")),
                        "server_tts": tts_route(voice_code, self.langs[voice_code].get("tts")) if tts_route else None,
                        "ui": self.ui.get(code) or self.ui.get(self.pack_for(code)) or self.ui["en-IN"]})
        return out

    def public(self):
        return {"id": self.form["id"], "title": self.form["title"], "note": self.form.get("note"),
                "llm": bool(self.llm_key), "groups": self.groups,
                "fields": [{"id": f, "label": s["label"], "required": bool(s.get("required")), "normal": s.get("normal"),
                            "labels": {c: p.get(f"label_{f}") for c, p in self.i18n.items()}}
                           for f, s in self.fields.items()]}

    # ---------- text helpers ----------
    def prepare(self, text):
        """Normalize, space out punctuation, turn spoken number words into digits."""
        t = PUNCT_RE.sub(r" \1 ", normalize(text))
        t = re.sub(r"\.(?!\d)", " . ", t)
        toks = t.split()
        short = len(toks) <= 3
        out = []
        for i, w in enumerate(toks):
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            if w in self.NUMS and (short or any(match(nxt, u) for u in self.UNITS)):
                v = self.NUMS[w]
                out.append(str(int(v)) if v == int(v) else str(v))
            else:
                out.append(w)
        t = self.re_hundred.sub(lambda m: str(int(m.group(1)) * 100), " ".join(out))
        return self.re_hundred_bare.sub("100", t)

    def is_neg(self, w):
        return w in self.NEG or any(w.endswith(s) and w != s for s in self.NEG_SUFFIX)

    def is_yes(self, toks):
        return any(w in self.YES for w in toks) and not any(w in self.NO for w in toks)

    def is_no(self, toks):
        return any(w in self.NO for w in toks)

    def says(self, text, phrases):
        """True if the normalized text contains any of the (normalized) phrases."""
        t = " " + " ".join(self.prepare(text).split()) + " "
        return any(f" {p} " in t or (len(p) > 6 and p in t) for p in phrases)

    # ---------- extraction ----------
    def extract(self, text, awaiting=None, subject="baby"):
        t = self.prepare(text)
        toks = t.split()
        segs = self._segments(toks, subject)
        out = {}
        for f, spec in self.fields.items():
            kind, mine = spec["type"], awaiting == f
            v = None
            if kind == "name":
                v = self._name(t, toks, mine)
            elif kind == "days":
                v = self._days(t, toks, mine)
            elif kind == "weight":
                v = self._weight(t, mine)
            elif kind == "temp":
                v = self._temp(t, toks, segs.get(spec.get("near"), []))
            elif kind == "bpm":
                v = self._bpm(segs.get(spec.get("near"), []))
            elif kind == "count":
                units = _alt(normalize(u) for u in spec.get("units", []))
                m = re.search(rf"(?<![\d.])(\d{{1,2}})\s*(?:{units})", t)
                v = int(m.group(1)) if m else None
            elif kind == "bool":
                for seg in segs.get(f, []):
                    r = self._bool(f, seg)
                    v = r if r is not None else v
            if v is not None:
                out[f] = v
        if self.llm_key:
            for f, v in self._llm(text, awaiting).items():
                out.setdefault(f, v)
        return out

    def _segments(self, toks, subject="baby"):
        """Split tokens at each symptom word, so 'saans tez, bukhar nahi' negates only fever.
        Tracks who is being talked about ('maa ko bukhar' vs 'bachche ko bukhar'), so a shared
        word like fever or fits lands on the mother's or the baby's field."""
        anchors = []
        for i, w in enumerate(toks):
            if w in self.TEMP:
                continue
            if any(match(w, k) for k in self.SUBJ["mother"]):
                subject = "mother"
                continue
            if any(match(w, k) for k in self.SUBJ["baby"]):
                subject = "baby"
                continue
            cands = [f for f, kw in self.bools.items() if any(match(w, k) for k in kw["topic"])]
            same = [f for f in cands if self.fields[f].get("who", "baby") == subject]
            if same:
                anchors.append((i, same[0]))
            # a sign that belongs only to the other person is left for the notes
        segs = {}
        for n, (i, f) in enumerate(anchors):
            end = anchors[n + 1][0] if n + 1 < len(anchors) else len(toks)
            seg = toks[i:end]
            seg = seg[:next((j for j, w in enumerate(seg) if w in PUNCT), len(seg))]
            kw = self.bools[f]
            for back in (1, 2):
                if i - back < 0:
                    break
                prev = toks[i - back]
                if prev in self.NEG_BEFORE or any(match(prev, k) for k in kw["yes"] + kw["no"]):
                    seg = [prev] + seg
                else:
                    break
            segs.setdefault(f, []).append(seg)
        return segs

    def _bool(self, f, seg):
        kw = self.bools[f]
        if any(match(w, k) for w in seg for k in kw["no"]):
            base = False
        elif any(match(w, k) for w in seg for k in kw["yes"]):
            base = True
        else:
            base = self.fields[f].get("alone")
        if base is None:
            return None
        return (not base) if any(self.is_neg(w) for w in seg) else base

    def _name(self, t, toks, awaiting):
        for w in toks:
            for alias, name in self.people:
                if match(w, alias):
                    return name
        m = self.re_possessive.search(t)
        if m and m.group(1) not in self.STOP:
            return _pretty(m.group(1))
        m = self.re_english_name.search(t)
        if m:
            w = m.group(1) or m.group(2)
            if w and w not in self.STOP:
                return _pretty(w)
        if awaiting:
            for w in toks:
                if w not in self.STOP and w not in self.YES and w not in self.NO and w not in PUNCT and not w[0].isdigit():
                    return _pretty(w)
        return None

    def _days(self, t, toks, awaiting):
        for rx, mult in ((self.re_days, 1), (self.re_day_first, 1), (self.re_weeks, 7)):
            m = rx.search(t)
            if m and 0 <= int(m.group(1)) * mult <= 60:
                return int(m.group(1)) * mult
        for i, w in enumerate(toks):
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            if w in self.ORD and (awaiting or any(match(nxt, d) for d in self.DAY)):
                return self.ORD[w]
        if awaiting:
            m = self.re_number.search(t)
            if m and float(m.group(1)).is_integer() and 0 <= float(m.group(1)) <= 60:
                return int(float(m.group(1)))
        return None

    def _weight(self, t, awaiting):
        m = self.re_kg.search(t)
        if m:
            grams = float(m.group(1)) * 1000
            if m.group(2) and (len(m.group(2)) == 3 or m.group(3)):
                grams += int(m.group(2))
            if 500 <= grams <= 6000:
                return int(round(grams))
        m = self.re_g.search(t)
        if m and 500 <= int(m.group(1)) <= 6000:
            return int(m.group(1))
        if awaiting:
            m = self.re_number.search(t)
            if m:
                v = float(m.group(1))
                grams = v * 1000 if v < 10 else v
                if 500 <= grams <= 6000:
                    return int(round(grams))
        return None

    def _temp(self, t, toks, segs):
        scope = [" ".join(s) for s in segs]
        if any(w in self.TEMP for w in toks):
            scope.append(t)
        for part in scope:
            for num in self.re_number.findall(part):
                v = float(num)
                if 34 <= v <= 43:
                    return round(v, 1)
                if 93 <= v <= 110:
                    return round((v - 32) * 5 / 9, 1)
        return None

    def _bpm(self, segs):
        for seg in segs:
            for num in self.re_number.findall(" ".join(seg)):
                if 20 <= float(num) <= 120:
                    return int(float(num))
        return None

    def confusable(self, text, lang):
        toks = self.prepare(text).split()
        for c in self.confusables:
            if c.get("lang", lang) != lang:
                continue
            if any(w in c["heard"] for w in toks) and not any(match(w, k) for w in toks for k in c["meant_words"]):
                return c
        return None

    def _llm(self, text, awaiting):
        """Optional: ask Gemini to fill fields the parser missed. Never decides danger signs."""
        types = {"name": "string", "days": "integer", "weight": "integer grams", "temp": "number Celsius",
                 "bpm": "integer", "bool": "true/false", "count": "integer", "select": "string"}
        keys = ", ".join(f"{f} ({types.get(s.get('type'), 'string')})" for f, s in self.fields.items())
        hint = f" The worker is answering a question about '{awaiting}'." if awaiting else ""
        prompt = (f"An ASHA health worker in India spoke this home-visit note, in any Indian language or a "
                  f"mix with English.{hint} Return one JSON object with exactly these keys: {keys}. "
                  f"Use null for anything not clearly said. Do not guess.\nNote: {text}")
        try:
            data = json.loads(gemini(prompt, self.llm_key, self.llm_model, as_json=True))
        except Exception:
            return {}
        return {f: v for f, v in ((f, self._coerce(f, data.get(f))) for f in self.fields) if v is not None}

    def _coerce(self, f, v):
        kind = self.fields[f]["type"]
        try:
            if v is None:
                return None
            if kind == "name":
                return str(v).strip() or None
            if kind == "bool":
                return v if isinstance(v, bool) else None
            v = float(v)
            lo, hi = {"days": (0, 60), "weight": (500, 6000), "temp": (30, 43), "bpm": (20, 120)}[kind]
            return (round(v, 1) if kind == "temp" else int(v)) if lo <= v <= hi else None
        except (TypeError, ValueError, KeyError):
            return None

    # ---------- output ----------
    def show(self, f, v, code=None):
        """Value as text: English for records, or in the prompt language for speech."""
        kind = self.fields[f]["type"]
        if v is None:
            return None
        if kind == "name" and code:
            return self.name_scripts.get(v, {}).get(self.lang_script.get(code), v)
        if kind == "weight":
            kg, g = divmod(int(v), 1000)
            if code:
                return self.t(code, "weight" if g else "weight_kg", kg=kg, g=g)
            return f"{v / 1000:g} kg"
        if kind == "bool":
            return self.t(code or "en-IN", "yes" if v else "no") or ("Yes" if v else "No")
        if kind == "temp":
            return f"{v}" if code else f"{v} °C"
        return str(v)

    def display(self, values):
        return {f: self.show(f, v) for f, v in values.items()}

    def readback(self, values, code, extra=None):
        """Short read-back: identity and numbers, then only what is abnormal, then 'rest normal'."""
        parts, abnormal = [], []
        for f in self.order:
            v, s = values.get(f), self.fields[f]
            if v is None:
                continue
            if s["type"] == "bool":
                if "normal" in s and v != s["normal"]:
                    abnormal.append(self.t(code, ("t_" if v else "f_") + f) or self.t(code, "label_" + f) or s["label"])
            else:
                rb = self.t(code, "rb_" + f, v=self.show(f, v, code))
                parts.append(rb or f"{self.t(code, 'label_' + f) or s['label']}: {self.show(f, v, code)}")
        if abnormal:
            parts.append(self.t(code, "rb_signs", list=", ".join(abnormal)))
            parts.append(self.t(code, "rb_rest_ok"))
        else:
            parts.append(self.t(code, "rb_all_ok"))
        if extra:
            parts.append(extra)
        p = self.i18n[code]
        return p.get("sep", ", ").join(x for x in parts if x) + p.get("stop", ". ") + self.t(code, "correct")

    def check_rules(self, values):
        """Fixed danger-sign rules. 'any' holds conditions or AND-lists of conditions;
        'unless' suppresses a milder rule when a stricter one fired."""
        ops = {"==": lambda a, b: a == b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
               ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
        cond = lambda c: values.get(c[0]) is not None and ops[c[1]](values[c[0]], c[2])
        clause = lambda x: all(cond(c) for c in x) if isinstance(x[0], list) else cond(x)
        fired = [r for r in self.form.get("rules", []) if any(clause(x) for x in r["any"])]
        ids = {r["id"] for r in fired}
        return [{"id": r["id"], "label": r["label"], "level": r.get("level", "refer")}
                for r in fired if not set(r.get("unless", [])) & ids]

    def rule_name(self, code, rule_id):
        return self.t(code, "rule_" + rule_id) or self.t(code, "label_" + rule_id) or rule_id

    def schedule(self, values, visit_date):
        s = self.form.get("schedule", {})
        age = values.get("baby_age_days")
        if age is None:
            return {}
        birth = visit_date - dt.timedelta(days=age)
        nxt = next((d for d in s.get("visit_days", []) if d > age), None)
        out = {"Date of birth (approx.)": birth.isoformat()}
        if nxt:
            out["Next home visit"] = f"Day {nxt}, {(birth + dt.timedelta(days=nxt)).isoformat()}"
        if s.get("vaccines"):
            out["Vaccines due"] = f"{s['vaccines']} on {(birth + dt.timedelta(days=s['vaccines_day'])).isoformat()}"
        return out


def gemini(prompt, key, model, as_json=False):
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0}}
    if as_json:
        body["generationConfig"]["responseMimeType"] = "application/json"
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]


def _pretty(w):
    return w.title() if w.isascii() else w


def script_of(text):
    """Unicode script name of the first non-Latin letter, e.g. DEVANAGARI, TAMIL, ARABIC."""
    for c in text:
        if c.isalpha() and not c.isascii():
            return unicodedata.name(c, "LATIN").split(" ")[0]
    return "LATIN"


GROUP = "__group__"


class Session:
    """One visit conversation:
    her own narrative -> one grouped follow-up for what is missing -> single questions if still
    missing -> 'anything else?' loop (notes) -> read back -> 'yes' -> saved.
    New information is accepted at every step, including during the read-back."""

    def __init__(self, engine, asha="ASHA", lang="hi-IN"):
        self.e, self.asha = engine, asha
        self.lang = engine.lang(lang)
        self.id = uuid.uuid4().hex[:12]
        self.values, self.state, self.awaiting = {}, "collect", None
        self.pending, self.pending_conf = None, None
        self.edits, self.tries, self.log = 0, 0, []
        self.last = None
        self.narrative, self.notes = None, []      # her own words, kept for the ANM
        self.group, self.group_cfg, self.more_done = [], {}, False
        self.asked_groups, self.group_tries = set(), {}
        self.history = []                          # snapshots for the spoken "undo"

    def _snap(self):
        self.history.append((dict(self.values), len(self.notes)))

    def _note(self, text):
        self.notes.append({"text": text, "at": now_iso()})

    def _apply(self, found, note=None):
        """Record a change (fields and/or a note) so it can be undone by voice."""
        if found or note:
            self._snap()
        self.values.update(found)
        if note:
            self._note(note)

    def chips(self):
        """Tap answers for the current question, in her language (fallback when speech fails)."""
        code = self.lang if self.e.has_pack(self.lang) else self.e.pack_for(self.lang)
        t = lambda k: self.e.t(code, k)
        if self.state == "ask" and self.awaiting == GROUP:
            return [t("chip_all_ok")] + ([t("no")] if self.group_cfg.get("no_means_normal") else [])
        if self.state == "ask" and self.awaiting and self.e.fields[self.awaiting]["type"] == "bool":
            return [t("yes"), t("no")]
        if self.state == "more":
            return [t("chip_done")]
        if self.state == "confirm":
            return [t("chip_confirm")]
        return []

    def asking(self):
        return list(self.group) if self.awaiting == GROUP else ([self.awaiting] if self.awaiting else [])

    def missing(self):
        return [f for f in self.e.required if self.values.get(f) is None]

    # Speech in the session language, plus an English gloss.
    def say(self, key=None, text_by_code=None, **kw):
        e, pack = self.e, self.e.pack_for(self.lang)
        make = text_by_code or (lambda code: e.t(code, key, **kw))
        en = make("en-IN")
        native = make(self.lang) if e.has_pack(self.lang) else (e.translate(en, self.lang) or make(pack))
        return {"say": native, "en": en, "voice_lang": self.lang if (e.has_pack(self.lang) or e.translator) else pack}

    def greeting(self):
        return self.say("greeting")

    def group_question(self, code, g, gm):
        e = self.e
        if g.get("ask") != "ask_group":
            return e.t(code, g["ask"])
        items = [e.t(code, "item_" + f) or e.t(code, "label_" + f) for f in gm]
        joined = items[0] if len(items) == 1 else ", ".join(items[:-1]) + e.t(code, "and") + items[-1]
        return e.t(code, "ask_group", items=joined)

    def prompt_texts(self):
        """The fixed prompts of a visit, so their audio can be generated before they are needed."""
        texts = [self.say(k)["say"] for k in ("greeting", "ack", "anything_else", "more", "go_on", "what_wrong")]
        for g in self.e.groups:
            subsets = [g["fields"]]
            if g.get("ask") == "ask_group":   # the usual "what is still missing" variants
                subsets += [[f for f in g["fields"] if f != x] for x in g["fields"]]
            texts += [self.say(text_by_code=lambda code, g=g, s=s: self.group_question(code, g, s))["say"] for s in subsets]
        return [t for t in texts if t]

    def turn(self, text, lang=None):
        if lang and lang in self.e.langs:
            self.lang = lang
        text = (text or "").strip()[:500]
        self.log.append({"who": "asha", "text": text, "at": now_iso()})
        reply = self._turn(text)
        self.last = reply
        self.log.append({"who": "bot", "text": reply["say"], "en": reply["en"], "at": now_iso()})
        if reply.get("record"):
            reply["record"]["log"] = list(self.log)
        reply.update(state=self.state, awaiting=self.awaiting, asking=self.asking(), missing=self.missing(), chips=self.chips(),
                     fields=self.e.display(self.values), lang=self.lang, notes=[n["text"] for n in self.notes])
        return reply

    def _understand(self, text, awaiting=None, subject="baby"):
        """Extract from the original text; for bridged languages also from its English translation."""
        found = self.e.extract(text, awaiting, subject)
        toks = self.e.prepare(text).split()
        if not self.e.has_pack(self.lang):
            en = self.e.translate(text, "en-IN", source=self.lang)
            if en:
                for f, v in self.e.extract(en, awaiting, subject).items():
                    found.setdefault(f, v)
                toks += self.e.prepare(en).split()
        return found, toks

    def _turn(self, text):
        if self.state == "saved":
            return self.say("already_saved")
        if not text:
            return self._next()
        if self.state == "clarify":
            c, original = self.pending_conf, self.pending
            toks = self.e.prepare(text).split()
            meant = any(match(w, k) for w in toks for k in c["meant_words"])
            words = [(c["meant"] if meant else "") if w in c["heard"] else w for w in self.e.prepare(original).split()]
            self.state, self.pending, self.pending_conf = "collect", None, None
            return self._collect(" ".join(words), check_confusable=False)
        if len(text.split()) <= 5 and self.e.says(text, self.e.UNDO):
            if self.history:
                self.values, n = self.history.pop()
                del self.notes[n:]
                return self._next(prefix="undone")
            return self._next()
        if self.state == "more":
            return self._more(text)
        if self.state == "confirm":
            found, toks = self._understand(text)
            changed = {f: v for f, v in found.items() if self.values.get(f) != v}
            if changed:
                self._apply(changed, text if len(toks) > 6 else None)
                self.edits += 1
                return self._next(prefix="updated")
            if self.e.is_yes(toks) and len(toks) <= 6:
                return self._save()
            if self.e.is_no(toks) and len(toks) <= 3:
                return self.say("what_wrong")
            # Something new that is not a form field: keep her words for the ANM and read back again.
            self._apply({}, text)
            return self._next(prefix="note_added")
        return self._collect(text)

    def _collect(self, text, check_confusable=True):
        conf = self.e.confusable(text, self.lang) if check_confusable else None
        if conf:
            self.state, self.pending, self.pending_conf = "clarify", text, conf
            return {"say": conf["ask"], "en": conf["ask_en"], "voice_lang": self.lang}
        asked = self.awaiting
        g = self.group_cfg if asked == GROUP else {}
        found, toks = self._understand(text, None if asked == GROUP else asked, g.get("subject", "baby"))
        if asked == GROUP:
            in_group = [f for f in found if f in self.group]
            # "Sab theek hai" answers every item with its normal value. For a "any danger sign?"
            # question, a plain "no", or naming only some signs, also means the rest are absent.
            all_ok = self.e.says(text, self.e.ALL_OK)
            if g.get("no_means_normal") and not all_ok and not in_group and self.e.is_yes(toks) and len(toks) <= 3:
                return self.say("go_on")  # "haan" -> which one?
            if all_ok or (g.get("no_means_normal") and (in_group or self.e.is_no(toks))):
                for f in self.group:
                    if f not in found and self.values.get(f) is None and "normal" in self.e.fields[f]:
                        found[f] = self.e.fields[f]["normal"]
        elif asked and asked not in found and self.e.fields[asked]["type"] == "bool":
            if self.e.is_yes(toks):
                found[asked] = True
            elif self.e.is_no(toks):
                found[asked] = False
        note = None
        if self.narrative is None:
            self.narrative = text
        elif not found and len(toks) > 3:
            note = text   # a detail we have no field for yet; never throw it away
        self._apply(found, note)
        self.tries = self.tries + 1 if asked and asked != GROUP and asked not in found else 0
        return self._next()

    def _more(self, text):
        """'Anything else?' loop: every addition is kept; a short 'no / that's all' moves on."""
        found, toks = self._understand(text)
        if not found and len(toks) <= 6:
            if self.e.says(text, self.e.DONE) or self.e.is_no(toks):
                self.more_done = True
                return self._next()
            if self.e.is_yes(toks) and len(toks) <= 3:
                return self.say("go_on")
        self._apply(found, text)
        return self.say("more")

    def _next(self, prefix=None):
        e = self.e
        pre = lambda code: (e.t(code, prefix) + " ") if prefix else ""
        miss = self.missing()
        first = [f for f in miss if e.fields[f]["type"] != "bool"]   # name, age, weight first
        if not first:
            for g in e.groups:
                gm = [f for f in g["fields"] if f in miss]
                if not gm:
                    continue
                tries = self.group_tries.get(g["id"], 0)
                if g["id"] not in self.asked_groups or (g.get("no_means_normal") and tries < 1):
                    # One open question for a whole group, in her words, instead of a yes/no per item.
                    if g["id"] in self.asked_groups:
                        self.group_tries[g["id"]] = tries + 1
                    self.asked_groups.add(g["id"])
                    self.group, self.group_cfg = gm, g
                    self.state, self.awaiting = "ask", GROUP
                    return self.say(text_by_code=lambda code, g=g, gm=gm: pre(code) + self.group_question(code, g, gm))
                first = gm[:1]
                break
            first = first or miss[:1]
        if first:
            f = first[0]
            self.state, self.awaiting = "ask", f
            def make(code):
                q = e.t(code, "ask_" + f) or ((e.t(code, "label_" + f) or e.fields[f]["label"]) + "?")
                parts = [q, e.t(code, "ex_" + f) if self.tries else None]
                return pre(code) + " ".join(p for p in parts if p)
            return self.say(text_by_code=make)
        if not self.more_done:
            self.state, self.awaiting = "more", None
            return self.say(text_by_code=lambda code: pre(code) + e.t(code, "anything_else"))
        self.state, self.awaiting = "confirm", None
        def make(code):
            extra = e.t(code, "notes_count", n=len(self.notes)) if self.notes else None
            return pre(code) + e.readback(self.values, code, extra)
        return self.say(text_by_code=make)

    def _save(self):
        e = self.e
        self.state = "saved"
        visit = dt.datetime.now(IST).date()
        alerts = e.check_rules(self.values)
        registers = []
        for r in e.form.get("registers", []):
            if r.get("computed") == "schedule":
                entries = e.schedule(self.values, visit)
            else:
                entries = {e.fields[f]["label"]: e.show(f, self.values.get(f))
                           for f in r["fields"] if self.values.get(f) is not None}
            registers.append({"name": r["name"], "entries": entries})
        lang = e.langs.get(self.lang, {})
        record = {"id": self.id, "form": e.form["id"], "asha": self.asha, "visit_date": visit.isoformat(),
                  "saved_at": now_iso(), "lang": self.lang, "lang_name": lang.get("name"),
                  "lang_native": lang.get("native"), "values": dict(self.values), "display": e.display(self.values),
                  "alerts": alerts, "registers": registers, "edits": self.edits, "zero_edit": self.edits == 0,
                  "narrative": self.narrative, "notes": self.notes}
        n = len(registers)
        levels = {a["level"] for a in alerts}
        key = ("saved_urgent" if "urgent" in levels else "saved_alert" if "refer" in levels
               else "saved_counsel" if alerts else None)
        if key:
            serious = [a for a in alerts if a["level"] != "counsel"] or alerts
            reply = self.say(text_by_code=lambda code: e.t(code, key, signs=", ".join(
                e.rule_name(code, a["id"]) for a in serious)))
        else:
            reply = self.say("saved_ok", n=n)
        return dict(reply, record=record)

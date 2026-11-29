# BoloBharo V2 — AI & Algorithms Pipeline Specification

## 1. Hybrid Pipeline Philosophy

BoloBharo adheres to a **clinical-first, hybrid intelligence** architecture:
1. **Speech Layer (Probabilistic AI)**: Transcribes acoustic signals across 22 scheduled Indian languages using acoustic models (Sarvam AI / WebSpeech / Piper).
2. **Identity Resolution Layer (Phonetic & Fuzzy Scoring)**: Matches spoken candidate names against localized household registries with explainable multi-signal weights.
3. **Clinical Extraction Layer (Deterministic Rule-Based)**: Parses symptoms, numbers, ordinals, and units using deterministic Indic script regex, dictionary lookups, and negation scopes.
4. **Triage Decision Layer (100% Deterministic Clinical Rules)**: Evaluates NHM sepsis criteria and vital thresholds without any generative or probabilistic model interference.
5. **Fallback Language Layer (Optional LLM)**: Used exclusively for translating auxiliary languages or bridging nuances.

```
[Spoken Utterance] 
       │
       ▼
[1. Speech Recognition] ──> Sarvam saaras:v4 / WebSpeech API
       │
       ▼
[2. Multilingual Normalization] ──> Unicode NFKC, Indic script conversion
       │
       ├──> [Beneficiary Intelligence] ──> RapidFuzz + Phonetic + Household weights
       │
       ├──> [Deterministic Extraction] ──> Regex + Ordinals + Negation Scoping
       │
       ▼
[3. Clinical Safety Rules] ──> NHM Guidelines (Fast breathing, Weight < 1.8kg)
       │
       ▼
[4. Spoken Dialogue Readback] ──> Human Affirmation Required ("हाँ सही है")
       │
       ▼
[5. Official Register Generation]
```

---

## 2. Beneficiary Matching Algorithm

### Normalization Pipeline
1. **Case & Space Normalization**: `.lower().strip()`, replace multiple spaces with single space.
2. **Punctuation Stripping**: Removal of diacritics, periods, quotes, and punctuation symbols.
3. **Indic-to-Roman & Script Canonicalization**: Normalize character variants (e.g. "कवित" vs "कविता", "Aarav" vs "Arav").
4. **Honorific & Title Stripping**: Removes prefixes and suffixes such as *Devi, Bai, Kumari, Sri, Smt, Shrimati, Bhai, Ben*.

### Explainable Multi-Signal Scoring Function
The matching confidence score $S \in [0.0, 1.0]$ for candidate $c$ given query input $q$ is defined as:

$$S(c, q) = w_n \cdot S_{\text{name}} + w_h \cdot S_{\text{household}} + w_l \cdot S_{\text{locality}} + w_g \cdot S_{\text{guardian}} + w_a \cdot S_{\text{age}}$$

Where weights are calibrated to prioritize identity over location:
- $w_n = 0.40$ (Name Similarity: Levenshtein ratio + token sort ratio via RapidFuzz)
- $w_h = 0.25$ (Household ID match: binary $1.0$ or $0.0$)
- $w_l = 0.15$ (Locality / Village similarity score)
- $w_g = 0.10$ (Mother / Guardian name similarity)
- $w_a = 0.10$ (Age consistency with visit context)

### Ambiguity Decision Gates:
- **Exact Match**: Top score $S \ge 0.85$ AND $(\text{Top Score} - \text{Runner-Up Score}) \ge 0.20$ &rarr; Auto-resolved candidate; opens profile with confirmation.
- **Ambiguous Match**: Multiple candidates with $S \ge 0.55$ AND score gap $< 0.20$ &rarr; Triggers targeted conversational disambiguation question naming localities or mothers.
- **No Match**: All candidates $S < 0.50$ &rarr; Proposes registering a new beneficiary or starting an unlinked draft.

---

## 3. Deterministic Extraction Engine

Implemented in `engine.py` without external LLM dependencies:
- **Numeral Parser**: Parses verbal numbers in English, Devanagari, Tamil, Telugu, Bengali, Kannada, Malayalam, Gujarati, etc. (e.g. *"दो किलो चार सौ ग्राम"* &rarr; `2400g`, *"3.2 kg"* &rarr; `3200g`).
- **Ordinal Date Parser**: Maps *"तीसरा दिन"* / *"ஏழாவது நாள்"* &rarr; `day: 3` / `day: 7`.
- **Negation Scoper**: Matches localized negation words (*"नहीं", "இல்லை", "లేదు", "না", "no"*) and suffix verb negations within a 4-word window to prevent attributing negative symptoms as present.
- **Subject Separation**: Differentiates mother from infant symptoms (*"माँ को बुखार"* sets `mother_fever=True`, `baby_fever=False`).

---

## 4. Triage Rules & Safety Boundaries

The triage engine in `engine.py` parses `forms/hbnc.json` rules:
```json
{
  "id": "fast_breathing",
  "when": {"breathing_fast": true},
  "level": "urgent",
  "label": "Fast breathing (≥60/min)",
  "action": "Refer immediately to CHC/District Hospital"
}
```
Under no circumstances may an AI model downgrade or suppress an urgent danger sign.

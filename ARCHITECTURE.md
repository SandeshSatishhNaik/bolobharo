# BoloBharo V2 — Master Architecture Specification

## 1. Product Objectives & Clinical Context

**BoloBharo (बोलो, भरो: "Speak it, fill it")** is an intelligent, voice-first clinical documentation and workflow system designed specifically for India's 1,000,000+ Accredited Social Health Activists (ASHA workers) and their supervising Auxiliary Nurse Midwives (ANMs).

The primary clinical focus is Newborn Home Visits (HBNC - Home Based Newborn Care), Maternal Postnatal Care (PNC), and Immunization Tracking, governed by the National Health Mission (NHM) HBNC Operational Guidelines (2014) and the Mother and Child Protection (MCP) card (2018).

### Core Pain Points Addressed:
1. **Administrative Overburden**: ASHA workers spend up to 40% of their working hours manually recording identical health observations across multiple paper registers (HBNC card, PNC register, Village Immunization Due List).
2. **Literacy & Linguistic Diversity**: Workers speak localized dialects across India's 22 scheduled constitutional languages, often lacking English or Roman keyboard typing proficiency.
3. **Missed Danger Signs**: Neonatal sepsis and complications (hypothermia, convulsions, chest indrawing, feeding difficulties) are often missed when caregivers provide unstructured narratives.
4. **Data Fragmentation**: Paper registers delay clinical intervention by ANMs and Medical Officers until physical monthly reviews.

---

## 2. User Roles & Personas

| Role | User Persona | Primary Interface | Key Capabilities |
| :--- | :--- | :--- | :--- |
| **ASHA Worker** | Kamla Devi (Rural Health Activist) | Mobile Voice Console (`/`) | Hands-free narrative capture, beneficiary lookup, voice-guided missing-field follow-up, audio readback, spoken undo/corrections, offline draft submission. |
| **ANM Supervisor** | Sunita Sharma (Auxiliary Nurse Midwife) | Supervisor Console (`/anm`) | Live visit stream, referral alert verification, triage acknowledging, follow-up scheduling, clinical audit, PDF/CSV export. |
| **Healthcare Administrator** | District RCH Officer | Form Builder & Settings | Dynamic workflow definition, form publishing, versioning, rule configuration, template management. |

---

## 3. End-to-End System Architecture

BoloBharo V2 is architected as a **Modular Monolith** designed for native, resource-efficient local execution (including Windows 11 and resource-constrained edge machines), offline-first resilience, and instant cloud-augmented speech processing.

```
                          +----------------------------------------------------+
                          |                   CLIENT LAYER                     |
                          |  +--------------------+    +--------------------+  |
                          |  |  ASHA Voice App    |    |  ANM Supervisor    |  |
                          |  |  (Vanilla JS/HTML) |    |  Console (HTML/JS) |  |
                          |  +--------------------+    +--------------------+  |
                          +-------------------------+--------------------------+
                                                    | HTTP / REST / SSE
                                                    v
                          +----------------------------------------------------+
                          |               FASTAPI MODULAR MONOLITH             |
                          |                                                    |
                          |  +----------------------------------------------+  |
                          |  | 1. Beneficiary Intelligence Engine           |  |
                          |  |    (Normalization, RapidFuzz, Scoring)       |  |
                          |  +----------------------------------------------+  |
                          |  | 2. Speech & Services Engine                  |  |
                          |  |    (Sarvam STT/TTS, Piper/eSpeak, WebSpeech) |  |
                          |  +----------------------------------------------+  |
                          |  | 3. Deterministic Extraction Engine           |  |
                          |  |    (Multilingual Indic regex, units, dates)  |  |
                          |  +----------------------------------------------+  |
                          |  | 4. Dialogue State Machine Engine             |  |
                          |  |    (Grouped questions, clarify, readback)    |  |
                          |  +----------------------------------------------+  |
                          |  | 5. Clinical Safety & Triage Rule Engine      |  |
                          |  |    (HBNC Sepsis, Weight thresholds, Referrals|  |
                          |  +----------------------------------------------+  |
                          |  | 6. Dynamic Form Builder Engine               |  |
                          |  |    (JSON Schemas, Versioning, Templates)     |  |
                          |  +----------------------------------------------+  |
                          |  | 7. Multi-Register Generation Engine          |  |
                          |  |    (HBNC register, PNC register, Vaccine due)|  |
                          |  +----------------------------------------------+  |
                          |  | 8. SQLite Persistence & Audit Engine         |  |
                          |  |    (Households, Beneficiaries, Visits, Audits|  |
                          |  +----------------------------------------------+  |
                          |  | 9. Referral & Task Management Engine         |  |
                          |  |    (State transitions, ANM triage)           |  |
                          |  +----------------------------------------------+  |
                          |  | 10. Document Export Engine                   |  |
                          |  |     (ReportLab PDF, CSV registers)           |  |
                          |  +----------------------------------------------+  |
                          +----------------------------------------------------+
                                                    |
                                    +---------------+---------------+
                                    |                               |
                                    v                               v
                       +-----------------------+       +------------------------+
                       |    LOCAL DATABASE     |       |    OPTIONAL CLOUD      |
                       | SQLite (bolobharo.db) |       | Sarvam AI (STT/TTS/Tr) |
                       | Local TTS Audio Cache |       | Gemini 2.5 (LLM nuance)|
                       +-----------------------+       +------------------------+
```

---

## 4. The Ten Logical Engines

### Engine 1: Beneficiary Intelligence Engine (`beneficiary_intelligence.py`)
- **Status**: IMPLEMENTED
- Resolves spoken names ("Aarav", "Kavya", "Baby of Sunita") against local registries.
- Multi-signal explainable ranking (Name phonetic/fuzzy 40%, Household 25%, Locality 15%, Guardian 10%, Age 10%).
- Strict ambiguity safety: never auto-assigns uncertain candidates; forces natural dialogue clarification.

### Engine 2: Speech & Services Engine (`services.py`)
- **Status**: IMPLEMENTED
- Cloud tier: Sarvam AI `saaras:v4` (STT with auto language identification), `bulbul:v3` ("roopa" natural female voice), `sarvam-translate:v1`.
- Local tier: Native browser `webkitSpeechRecognition`, `speechSynthesis`, offline Piper TTS ONNX models, and eSpeak-ng fallback.
- Audio disk caching ensures repeat voice prompts cost 0 API calls.

### Engine 3: Deterministic Multilingual Extraction Engine (`engine.py`)
- **Status**: IMPLEMENTED
- Language-neutral rules across 12 built-in language packs (Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Urdu, Kannada, Odia, Malayalam, Punjabi, English) + 11 bridged languages.
- Script-aware numeral extraction ("तीसरा दिन", "3", "३", "மூன்றாவது நாள்", "2 কেজি ১০০ গ্রাম").
- Negation scoping with prefix and suffix support (e.g., Tamil *"குடிக்கவில்லை"*).
- Subject attribution separating mother from infant (*"माँ को बुखार"* vs *"बच्चे को बुखार"*).

### Engine 4: Dialogue State Machine Engine (`engine.py`)
- **Status**: IMPLEMENTED
- State transitions: `init` &rarr; `narrative` &rarr; `clarify` &rarr; `ask` (grouped missing fields) &rarr; `sweep` (danger signs) &rarr; `mother` &rarr; `more` (unstructured notes) &rarr; `confirm` (spoken readback) &rarr; `saved`.
- Conversational undo (*"पिछला हटाओ"*) and spoken corrections (*"नहीं, वज़न 2 किलो 600"*).

### Engine 5: Clinical Safety & Triage Rule Engine (`engine.py`, `forms/hbnc.json`)
- **Status**: IMPLEMENTED
- Strict 3-level deterministic triage:
  - `urgent`: Immediate referral (sepsis signs, chest indrawing, weight < 1.8 kg, convulsions, maternal hemorrhage).
  - `refer`: Medical Officer evaluation (jaundice day 1–2, weight 1.8–2.4 kg, fever).
  - `counsel`: Home care / Kangroo Mother Care (KMC) reinforcement.
- **Rule Boundary**: No LLM ever determines referral urgency; clinical thresholds remain 100% deterministic.

### Engine 6: Dynamic Form Builder Engine (`dynamic_forms.py`)
- **Status**: IMPLEMENTED
- Configurable schema builder allowing administrators to construct, clone, and publish form definitions.
- Supported field types: Text, Number, Date, Boolean, Measurement, Single/Multi Selection, Structured Observation, Notes.
- Form versioning: Every visit retains an immutable snapshot of the form version used at execution time.

### Engine 7: Multi-Register Generation Engine (`engine.py`, `export_engine.py`)
- **Status**: IMPLEMENTED
- Automatically fills 3 distinct health registries from one narrative:
  1. HBNC Home Visit Register (Government Form).
  2. Maternal Postnatal Care (PNC) Register.
  3. Village Immunization Due List with forward-projected target vaccination dates.

### Engine 8: SQLite Persistence & Audit Engine (`database.py`)
- **Status**: IMPLEMENTED
- ACID-compliant relational persistence via SQLite.
- Core relational schema: `users`, `households`, `beneficiaries`, `visits`, `observations`, `forms`, `form_versions`, `referrals`, `audit_events`.
- Immutable audit log tracking state transitions, corrections, and confirmations.

### Engine 9: Referral & Task Management Engine (`backend.py`)
- **Status**: IMPLEMENTED
- Clinical follow-up tracking with defined lifecycles: `draft` &rarr; `pending` &rarr; `acknowledged` &rarr; `in_progress` &rarr; `completed` &rarr; `cancelled`.
- Supervisor triage with non-destructive observation reviews (supervisors cannot silently edit original ASHA field observations).

### Engine 10: Document Export Engine (`export_engine.py`)
- **Status**: IMPLEMENTED
- Generates clean, clinical PDF Visit Reports via ReportLab.
- Generates CSV exports for aggregate analytics and HMIS/RCH data transfers.

---

## 5. Feature Implementation Matrix

| Module / Feature | Architecture Status | Implementation Notes |
| :--- | :--- | :--- |
| **Deterministic Multilingual Extraction** | **IMPLEMENTED** | Validated across 12 Indic languages + English in `engine.py`. |
| **Speech STT / TTS Cloud Integration** | **IMPLEMENTED** | Active Sarvam `saaras:v4` + `bulbul:v3` + WAV caching. |
| **ASHA Voice Console** | **IMPLEMENTED** | HTML5/CSS3/JS hands-free interface with type fallback. |
| **ANM Supervisor Dashboard** | **IMPLEMENTED** | Real-time visit feed with alert prioritization. |
| **Beneficiary Intelligence Engine** | **IMPLEMENTED** | RapidFuzz + phonetic + multi-factor scoring in `beneficiary_intelligence.py`. |
| **Household & Location Disambiguation**| **IMPLEMENTED** | Contextual disambiguation for identical names. |
| **SQLite Relational Persistence** | **IMPLEMENTED** | Relational schema in `database.py`. |
| **FastAPI REST API (V2)** | **IMPLEMENTED** | Pydantic V2 validated endpoints with V1 backward compatibility. |
| **Dynamic Form Builder** | **IMPLEMENTED** | Form creation, versioning, and template generation. |
| **Audit Event Logging** | **IMPLEMENTED** | Tamper-evident action logging in `audit_events`. |
| **Referral Workflow Management** | **IMPLEMENTED** | Triage lifecycle with supervisor acknowledgement. |
| **PDF & CSV Export Engine** | **IMPLEMENTED** | ReportLab PDF generator and CSV structured export. |
| **IndexedDB Offline PWA Sync** | **PLANNED** | Scheduled for BoloBharo V2.1. |
| **Direct RCH / ANMOL Portal Write API**| **PLANNED** | Awaiting National Health Authority public write endpoints. |

---

## 6. Clinical Safety & Ethical Guardrails

1. **Human Confirmation Boundary**: No data is permanently committed to official health registers without explicit readback and ASHA affirmative voice confirmation (*"हाँ सही है"*).
2. **Clinical Decision Support (CDS) Boundaries**:boloBharo generates triage advice, never diagnostic pronouncements. Danger signs explicitly state *"Refer — verify with Medical Officer"*.
3. **No Hallucinated Fields**: Extraction rules only extract information explicitly uttered by the health worker. Omitted fields trigger structured clarifying questions.
4. **Synthetic Demonstration Data**: All bundled sample records are strictly synthetic test beneficiaries (Sunita Devi, Kavya, Aarav, Priya). No real-world patient records are stored.

---

## 7. Version Control & Evolution Strategy

BoloBharo V2 adheres strictly to **non-breaking architectural evolution**:
- The legacy standard-library routes (`/api/session`, `/api/turn`, `/api/records`) remain functional.
- The V2 API (`/api/v1/...`) operates concurrently using FastAPI, standard Pydantic models, and SQLite transactions.
- Upgrading does not require Docker or cloud dependencies; local native execution on Windows 11 with standard Python is a first-class citizen.

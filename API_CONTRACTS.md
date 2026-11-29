# BoloBharo V2 — API Contracts & Protocol Specifications

## Base URL
- Production / Local: `http://localhost:8000`
- API Version: `v1` (`/api/v1`)
- Legacy V1 compatibility endpoints are mirrored at `/api/*`

---

## 1. System Health

### `GET /health`
Returns service availability, connected AI providers, database status, and active form configuration.

**Response `200 OK`**:
```json
{
  "status": "healthy",
  "version": "2.0.0",
  "services": {
    "stt": true,
    "tts": true,
    "translate": true
  },
  "database": "connected",
  "active_form": "hbnc"
}
```

---

## 2. Beneficiary & Household APIs

### `POST /api/v1/beneficiaries/search`
Searches and scores candidate beneficiaries using multi-factor identity matching.

**Request Body**:
```json
{
  "query": "Kavya",
  "locality": "Lakshmipura",
  "household_id": null,
  "guardian_name": null,
  "threshold": 0.55
}
```

**Response `200 OK`**:
```json
{
  "query": "Kavya",
  "status": "ambiguous",
  "total_candidates": 2,
  "candidates": [
    {
      "beneficiary_id": "BEN-2026-002",
      "full_name": "Kavya Ramesh",
      "spoken_name": "Kavya",
      "gender": "female",
      "date_of_birth": "2026-10-15",
      "age_days": 45,
      "guardian_name": "Radha Ramesh",
      "household_id": "HH-LK-001",
      "village": "Rampur",
      "locality": "Lakshmipura",
      "score": 0.94,
      "evidence": {
        "name_match": 1.0,
        "locality_match": 1.0,
        "household_match": 0.0
      }
    },
    {
      "beneficiary_id": "BEN-2026-003",
      "full_name": "Kavya Suresh",
      "spoken_name": "Kavya",
      "gender": "female",
      "date_of_birth": "2026-11-01",
      "age_days": 28,
      "guardian_name": "Lakshmi Suresh",
      "household_id": "HH-NV-004",
      "village": "Rampur",
      "locality": "Nava Basti",
      "score": 0.62,
      "evidence": {
        "name_match": 1.0,
        "locality_match": 0.0,
        "household_match": 0.0
      }
    }
  ],
  "clarification_prompt": "I found 2 beneficiaries named Kavya: one in Lakshmipura (mother Radha), and one in Nava Basti (mother Lakshmi). Which one are you visiting?"
}
```

### `GET /api/v1/beneficiaries/{id}`
Retrieves complete profile details for an authorized beneficiary.

**Response `200 OK`**:
```json
{
  "beneficiary_id": "BEN-2026-001",
  "full_name": "Aarav Sharma",
  "spoken_name": "Aarav",
  "gender": "male",
  "date_of_birth": "2026-11-20",
  "guardian_name": "Sunita Sharma",
  "household_id": "HH-RP-014",
  "village": "Rampur",
  "locality": "Purana Gaon",
  "registration_status": "active",
  "previous_visits_count": 1,
  "last_visit_date": "2026-11-23"
}
```

### `GET /api/v1/beneficiaries/{id}/visits`
Retrieves past confirmed visit history.

### `GET /api/v1/households/{id}`
Retrieves household metadata and registered members.

---

## 3. Clinical Visits & Dialogue APIs

### `POST /api/v1/visits`
Initializes a new clinical visit workflow for an ASHA worker.

**Request Body**:
```json
{
  "asha_id": "ASHA-001",
  "asha_name": "Kamla Devi",
  "beneficiary_id": "BEN-2026-001",
  "form_id": "hbnc",
  "language_code": "hi-IN"
}
```

**Response `201 Created`**:
```json
{
  "visit_id": "VIS-9b48c10a",
  "status": "draft",
  "state": "narrative",
  "greeting": "नमस्ते दीदी! आरव की विज़िट के बारे में बोलिए।",
  "form_title": "HBNC Newborn Home Visit",
  "form_version": 1
}
```

### `POST /api/v1/visits/{id}/turns`
Submits a spoken or typed turn utterance within an active visit.

**Request Body**:
```json
{
  "text": "बच्चा 2 किलो 400 ग्राम सांस थोड़ी तेज़ है बुखार नहीं है दूध ठीक पी रहा है",
  "language_code": "hi-IN"
}
```

**Response `200 OK`**:
```json
{
  "visit_id": "VIS-9b48c10a",
  "state": "ask",
  "say": "बच्चे में कोई खतरे का लक्षण? जैसे सुस्ती, ठंडा शरीर, झटके, पसली चलना या पीलिया?",
  "extracted_values": {
    "baby_weight_grams": 2400,
    "breathing_fast": true,
    "fever": false,
    "feeding_well": true
  },
  "missing_fields": ["lethargic", "cold_body", "convulsions", "chest_indrawing", "jaundice"],
  "alerts": [
    {
      "id": "fast_breathing",
      "label": "Fast breathing (≥60/min)",
      "level": "urgent"
    }
  ],
  "progress": {
    "filled": 6,
    "total": 12
  }
}
```

### `POST /api/v1/visits/{id}/confirm`
Explicit human confirmation to freeze observations and generate official registers.

**Response `200 OK`**:
```json
{
  "visit_id": "VIS-9b48c10a",
  "status": "confirmed",
  "confirmed_at": "2026-11-29T16:03:45+05:30",
  "alerts_count": 2,
  "registers_generated": [
    "HBNC home visit register",
    "Postnatal care register",
    "Immunisation due list"
  ]
}
```

---

## 4. Supervisor & Referral APIs

### `GET /api/v1/visits`
Query visits with filtering (`status=confirmed|draft`, `asha_id`, `alerts_only=true`).

### `GET /api/v1/referrals`
Retrieves pending or active clinical referral tasks for ANM triage.

**Response `200 OK`**:
```json
[
  {
    "referral_id": "REF-001",
    "visit_id": "VIS-9b48c10a",
    "beneficiary_name": "Aarav Sharma",
    "guardian_name": "Sunita Sharma",
    "locality": "Purana Gaon",
    "level": "urgent",
    "danger_sign": "Fast breathing (≥60/min)",
    "status": "pending_acknowledgement",
    "created_at": "2026-11-29T16:03:45+05:30"
  }
]
```

### `PATCH /api/v1/referrals/{id}`
Updates referral status (`status`: `acknowledged` | `in_progress` | `completed`).

### `GET /api/v1/dashboard/summary`
Returns aggregate statistics for ANM supervisors:
```json
{
  "total_visits": 14,
  "urgent_referrals": 3,
  "zero_edit_rate": 92.8,
  "language_breakdown": {
    "हिन्दी": 8,
    "தமிழ்": 4,
    "English": 2
  }
}
```

---

## 5. Dynamic Form Builder APIs

### `GET /api/v1/forms`
Lists all available clinical forms and templates.

### `POST /api/v1/forms`
Creates or publishes a dynamic form schema with fields, validations, and rules.

---

## 6. Document Export APIs

### `GET /api/v1/exports/visits.csv`
Streams CSV formatted registers.

### `GET /api/v1/exports/visits/{id}.pdf`
Generates and downloads a clinical PDF visit summary with observation tables and danger signs.

# BoloBharo V2 — Relational Data Dictionary

## 1. Schema Diagram (Entity-Relationship)

```
+---------------+        1:N        +------------------+
|  households   | ----------------- |  beneficiaries   |
+---------------+                   +------------------+
        |                                     |
        | 1:N                                 | 1:N
        v                                     v
+---------------+        1:N        +------------------+
|  audit_events |                   |      visits      |
+---------------+                   +------------------+
                                        |          |
                                    1:N |          | 1:N
                                        v          v
                            +---------------+  +----------------+
                            | observations  |  |   referrals    |
                            +---------------+  +----------------+
```

---

## 2. Table Specifications

### Table: `households`
Stores geographic, community, and household dwelling references.
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | VARCHAR(64) | PRIMARY KEY | Unique household identifier (e.g. `HH-LK-001`). |
| `household_code` | VARCHAR(32) | UNIQUE, NOT NULL | Village register reference number. |
| `head_of_household`| VARCHAR(128)| NOT NULL | Spoken name of household head. |
| `village` | VARCHAR(64) | NOT NULL | Administrative revenue village name. |
| `locality` | VARCHAR(64) | NOT NULL | Hamlet, tola, or neighborhood. |
| `address_desc` | TEXT | NULLABLE | Landmark or house location description. |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Record creation timestamp. |

### Table: `beneficiaries`
Stores individual health beneficiaries (infants, mothers, children).
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | VARCHAR(64) | PRIMARY KEY | Unique beneficiary identifier (e.g. `BEN-2026-001`). |
| `household_id` | VARCHAR(64) | FOREIGN KEY &rarr; `households(id)` | Household dwelling linkage. |
| `first_name` | VARCHAR(64) | NOT NULL | Beneficiary given name. |
| `last_name` | VARCHAR(64) | NULLABLE | Family or caste surname. |
| `spoken_name` | VARCHAR(64) | NOT NULL, INDEXED | Common localized or phonetic spoken name. |
| `gender` | VARCHAR(16) | NOT NULL | `female`, `male`, `other`. |
| `date_of_birth` | DATE | NULLABLE | Confirmed date of birth. |
| `guardian_name` | VARCHAR(128)| NOT NULL | Mother or primary caretaker name. |
| `status` | VARCHAR(32) | DEFAULT 'active' | `active`, `migrated`, `closed`. |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Registration timestamp. |

### Table: `visits`
Encapsulates a clinical interaction session between an ASHA worker and a beneficiary.
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | VARCHAR(64) | PRIMARY KEY | Unique visit identifier (e.g. `VIS-9b48c10a`). |
| `beneficiary_id`| VARCHAR(64) | FOREIGN KEY &rarr; `beneficiaries(id)` | Beneficiary undergoing visit. |
| `asha_name` | VARCHAR(128)| NOT NULL | Name of reporting ASHA activist. |
| `form_id` | VARCHAR(64) | NOT NULL | Clinical form code (e.g. `hbnc`). |
| `form_version` | INTEGER | NOT NULL | Version of the schema at time of visit. |
| `language_code` | VARCHAR(16) | NOT NULL | Spoken language (e.g. `hi-IN`, `ta-IN`). |
| `status` | VARCHAR(32) | NOT NULL | `draft`, `in_progress`, `confirmed`, `archived`. |
| `narrative` | TEXT | NULLABLE | Complete raw verbatim transcription. |
| `notes` | JSON | DEFAULT '[]' | Ancillary clinical observations not mapped to form. |
| `edits_count` | INTEGER | DEFAULT 0 | Count of spoken corrections made by worker. |
| `zero_edit` | BOOLEAN | DEFAULT 1 | Whether visit was saved with zero manual corrections. |
| `confirmed_at` | DATETIME | NULLABLE | Timestamp when ASHA affirmed accuracy. |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Session initiation timestamp. |

### Table: `observations`
Stores normalized, structured clinical values extracted during a visit.
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Surrogate key. |
| `visit_id` | VARCHAR(64) | FOREIGN KEY &rarr; `visits(id)` | Associated visit session. |
| `field_key` | VARCHAR(64) | NOT NULL, INDEXED | Standard clinical field code (e.g. `baby_weight_grams`). |
| `value_raw` | TEXT | NOT NULL | Extracted textual representation. |
| `value_normalized`| TEXT | NOT NULL | Normalized canonical representation. |
| `unit` | VARCHAR(32) | NULLABLE | Measurement unit (`kg`, `celsius`, `/min`). |
| `is_abnormal` | BOOLEAN | DEFAULT 0 | Flag indicating out-of-range clinical value. |
| `confidence` | FLOAT | DEFAULT 1.0 | Extraction confidence score. |

### Table: `referrals`
Tracks clinical danger signs requiring ANM or Medical Officer intervention.
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | VARCHAR(64) | PRIMARY KEY | Unique referral tracking number. |
| `visit_id` | VARCHAR(64) | FOREIGN KEY &rarr; `visits(id)` | Source clinical encounter. |
| `beneficiary_id`| VARCHAR(64) | FOREIGN KEY &rarr; `beneficiaries(id)` | Subject in need of care. |
| `alert_id` | VARCHAR(64) | NOT NULL | Rule code (e.g. `fast_breathing`, `chest_indrawing`). |
| `label` | VARCHAR(256)| NOT NULL | Clinical alert title. |
| `urgency_level` | VARCHAR(32) | NOT NULL | `urgent` (refer now), `refer` (eval), `counsel`. |
| `status` | VARCHAR(32) | DEFAULT 'pending_acknowledgement' | Triage state. |
| `anm_notes` | TEXT | NULLABLE | Follow-up instructions from ANM. |
| `acknowledged_at`| DATETIME | NULLABLE | When supervisor verified the alert. |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Detection timestamp. |

### Table: `forms` & `form_versions`
Stores configurable dynamic form definitions and version histories.
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | VARCHAR(64) | PRIMARY KEY | Form identifier (e.g. `hbnc`, `pnc`). |
| `title` | VARCHAR(128)| NOT NULL | Human-readable form title. |
| `description` | TEXT | NULLABLE | Clinical purpose description. |
| `current_version`| INTEGER | DEFAULT 1 | Latest published schema version. |
| `schema_json` | JSON / TEXT | NOT NULL | Field definitions, types, prompts, rules. |
| `is_active` | BOOLEAN | DEFAULT 1 | Whether available for field selection. |

### Table: `audit_events`
Immutable audit log for clinical traceability and legal accountability.
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | Event ID. |
| `entity_type` | VARCHAR(32) | NOT NULL | `visit`, `referral`, `beneficiary`, `form`. |
| `entity_id` | VARCHAR(64) | NOT NULL, INDEXED | Identifier of affected entity. |
| `action` | VARCHAR(32) | NOT NULL | `create`, `turn_update`, `confirm`, `triage_ack`. |
| `actor_name` | VARCHAR(128)| NOT NULL | User or system performing action. |
| `details` | JSON / TEXT | NULLABLE | Before/after state or metadata payload. |
| `created_at` | DATETIME | DEFAULT CURRENT_TIMESTAMP | Exact event timestamp. |

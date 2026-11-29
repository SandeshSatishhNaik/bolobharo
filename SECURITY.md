# BoloBharo V2 — Security, Privacy & Compliance Architecture

## 1. Compliance Context

BoloBharo is designed in accordance with India's **Digital Personal Data Protection Act (DPDPA 2023)** and the **National Digital Health Blueprint (NDHB)** established by the Ministry of Health and Family Welfare (MoHFW).

---

## 2. Protected Health Information (PHI) Handling

1. **Principle of Data Minimization**:
   - The application collects strictly the health observations required for official NHM registers (HBNC card, PNC register, MCP card).
   - Household-level access boundaries: Opening one beneficiary profile does not expose unrelated clinical records of other household members.
2. **De-Identification in Demonstration Environments**:
   - All bundled demo data uses strictly synthetic identities, randomized phone numbers, and simulated dates.
   - Real patient data is never committed to Git or stored in sample fixtures.
3. **Audio Discard & Local Synthesis**:
   - Transcribed raw audio stream buffers are discarded after inference.
   - Synthesized server audio files are cached locally by text hash and contain only system prompt phrases (no patient names or identifiable clinical measurements).

---

## 3. Storage & Network Security

1. **Local Database Security**:
   - SQLite database (`bolobharo.db`) stored under protected directory permissions (`data/`).
   - SQLite transactions ensure atomic writes, preventing corrupted partial visit entries during power losses.
2. **API Secret Management**:
   - Keys (`SARVAM_API_KEY`, `GEMINI_API_KEY`) are managed via `.env` files and environment variables.
   - `.env` is permanently excluded from source control via `.gitignore`.
3. **Audit Logging**:
   - The `audit_events` table maintains an immutable log of every visit creation, turn submission, spoken correction, human confirmation, and ANM referral acknowledgement.
   - Deletion of confirmed clinical records is strictly disallowed in the API.

---

## 4. Role-Based Access Boundaries

| Action | ASHA Role | ANM Supervisor Role | System Administrator |
| :--- | :---: | :---: | :---: |
| Conduct Spoken Visit | Allowed | Read-Only | Read-Only |
| Confirm Visit & Registers | Allowed | Not Allowed | Not Allowed |
| Acknowledge Clinical Referrals | View Only | Allowed | Allowed |
| Modify Dynamic Form Schemas | View Only | View Only | Allowed |
| Export Health Records (PDF/CSV) | Restricted | Allowed | Allowed |
| Direct Edit of ASHA Observations| **Forbidden** | **Forbidden** | **Forbidden** |

*Note: Supervisors cannot silently edit or overwrite an ASHA worker's direct clinical observations.*

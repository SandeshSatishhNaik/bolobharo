"""BoloBharo V2 — Master Automated Verification Test Suite.

Executes all verification gates:
1. Core Deterministic Multilingual Engine & Dialogue Rules (test_engine)
2. Beneficiary Intelligence & 5 Scenario Disambiguation (test_beneficiary)
3. SQLite Relational Persistence, Audit Logging, & Restart Survival
4. Dynamic Form Builder, Adaptive Question Analysis, & Rule CDS
5. ReportLab PDF & CSV Export Verification
6. FastAPI V2 REST Contracts & Legacy V1 Compatibility Endpoints
"""
import copy
import io
import json
import os
import sys

# Ensure local bolobharo path
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 1. Existing Engine Test Import
import test_engine

# 2. V2 Modules
from beneficiary_intelligence import BeneficiaryIntelligenceEngine, VoiceCommandRegistry
from database import Database
from dynamic_forms import DynamicFormManager, FormSchema
from export_engine import generate_visit_pdf, generate_visits_csv
from fastapi.testclient import TestClient
from backend import app


def run_all_tests():
    print("=" * 70)
    print("  BOLOBHARO V2 — MASTER AUTOMATED VERIFICATION SUITE")
    print("=" * 70)

    # ------------------ TEST SUITE 1: EXISTING ENGINE ------------------
    print("\n[SUITE 1/6] Running Core Deterministic Multilingual Engine Tests...")
    test_engine.test_devanagari_note()
    test_engine.test_roman_hinglish_and_number_words()
    test_engine.test_temperature_and_breath_rate()
    test_engine.test_many_languages()
    test_engine.test_full_dialogue_open_questions_notes_correction_and_alert()
    test_engine.test_all_fine_answers_the_grouped_questions()
    test_engine.test_mother_and_baby_are_told_apart()
    test_engine.test_danger_sweep_naming_one_sign_clears_the_rest()
    test_engine.test_new_info_during_readback_is_kept()
    test_engine.test_tamil_dialogue_speaks_tamil()
    test_engine.test_confusable_saas_is_clarified()
    test_engine.test_bridged_language_without_and_with_translator()
    print("  ✓ All 12 deterministic multilingual engine tests passed!")

    # ------------------ TEST SUITE 2: BENEFICIARY INTELLIGENCE ------------------
    print("\n[SUITE 2/6] Running Beneficiary Intelligence & Disambiguation Tests...")
    bi = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()

    # Scenario A: Exact Match
    res_a = bi.resolve("Aarav")
    assert res_a.status == "exact_match", f"Expected exact_match, got {res_a.status}"
    assert res_a.top_candidate.beneficiary.id == "BEN-2026-001"
    print("  ✓ Scenario A (Exact Match: Aarav) passed.")

    # Scenario B: Multiple Matches (Ambiguity)
    res_b = bi.resolve("Kavya")
    assert res_b.status == "ambiguous", f"Expected ambiguous, got {res_b.status}"
    assert res_b.total_candidates == 3
    assert "Lakshmipura" in (res_b.clarification_prompt or "")
    print("  ✓ Scenario B (Ambiguity Disambiguation: 3 Kavyas) passed.")

    # Scenario C: No Match
    res_c = bi.resolve("Ananya")
    assert res_c.status == "no_match", f"Expected no_match, got {res_c.status}"
    assert res_c.required_action == "register_or_draft"
    print("  ✓ Scenario C (No Match & New Registration) passed.")

    # Scenario D: Existing Beneficiary History
    res_d = bi.resolve("Aarav")
    assert len(res_d.top_candidate.beneficiary.previous_visits) == 1
    print("  ✓ Scenario D (Existing History Retrieval) passed.")

    # Scenario E: Location-based Disambiguation
    res_e = bi.resolve("Kavya from Lakshmipura")
    assert res_e.candidates[0].beneficiary.locality == "Lakshmipura"
    assert res_e.candidates[0].score > [c for c in res_e.candidates if c.beneficiary.locality == "Nava Basti"][0].score
    print("  ✓ Scenario E (Locality-based Disambiguation) passed.")

    # Multilingual Script & Phonetics
    res_dev = bi.resolve("आरव")
    assert res_dev.top_candidate.beneficiary.id == "BEN-2026-001"
    res_phon = bi.resolve("Arav")
    assert res_phon.top_candidate.beneficiary.id == "BEN-2026-001"
    print("  ✓ Indic script ('आरव') and phonetic spelling ('Arav') resolution passed.")

    # ------------------ TEST SUITE 3: RELATIONAL PERSISTENCE & AUDIT ------------------
    print("\n[SUITE 3/6] Running SQLite Relational Database & Audit Persistence Tests...")
    test_db_path = os.path.join(HERE, "data", "test_bolobharo.db")
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    db = Database(test_db_path)
    db.seed_synthetic_data()

    # Verify seed data
    users = db.get_user("ASHA-001")
    assert users["full_name"] == "Kamla Devi"
    hhs = db.list_households()
    assert len(hhs) >= 6
    bens = db.list_beneficiaries()
    assert len(bens) >= 6

    # Create and update visit
    v = db.create_visit("VIS-SUITE-001", "Kamla Devi", "hbnc", "hi-IN", "BEN-2026-001")
    assert v["id"] == "VIS-SUITE-001"
    assert v["status"] == "draft"

    db.update_visit_turn("VIS-SUITE-001", "बच्चा 2 किलो 400 ग्राम सांस तेज़ है", {"baby_weight_grams": 2400, "breathing_fast": True}, [], [{"id": "fast_breathing", "label": "Fast breathing", "level": "urgent"}], [])
    v_conf = db.confirm_visit("VIS-SUITE-001", [{"name": "HBNC register", "entries": {"Weight": "2.4 kg"}}], actor_name="Kamla Devi")
    assert v_conf["status"] == "confirmed"

    # Verify referral auto-generation
    refs = db.list_referrals()
    assert len(refs) >= 1
    assert any(r["alert_id"] == "fast_breathing" for r in refs)

    # Referral triage status transition
    ref_id = refs[0]["id"]
    updated_ref = db.update_referral_status(ref_id, "acknowledged", "ANM Sunita", "Verified with ASHA")
    assert updated_ref["status"] == "acknowledged"

    # Test application restart / persistence survival
    del db
    db_reopened = Database(test_db_path)
    reopened_v = db_reopened.get_visit("VIS-SUITE-001")
    assert reopened_v is not None
    assert reopened_v["status"] == "confirmed"
    assert reopened_v["observations"]["baby_weight_grams"] == "2400"
    audits = db_reopened.list_audit_events()
    assert len(audits) >= 3
    print("  ✓ Relational persistence, referral transitions, and restart survival passed.")

    # ------------------ TEST SUITE 4: DYNAMIC FORM BUILDER ------------------
    print("\n[SUITE 4/6] Running Dynamic Form Engine & Adaptive CDS Tests...")
    fm = DynamicFormManager(db_reopened)
    forms = fm.list_forms()
    assert len(forms) >= 4, f"Expected 4 form templates, found {len(forms)}"

    # Adaptive missing field analysis
    missing_pnc = fm.analyze_missing_fields("pnc", {"mother_name": "Radha"})
    assert any(f.key == "mother_bleeding" for f in missing_pnc)

    # Clinical CDS Rule Evaluation
    alerts_pnc = fm.evaluate_rules("pnc", {"mother_name": "Radha", "mother_bleeding": True})
    assert any(a["id"] == "maternal_hemorrhage" for a in alerts_pnc)

    # Form cloning
    cloned_wash = fm.duplicate_form("general_household", "wash_village_custom", "Custom Village WASH Survey")
    assert cloned_wash.id == "wash_village_custom"
    assert len(cloned_wash.fields) == len(fm.get_form("general_household").fields)
    print("  ✓ Dynamic form templates, missing fields, CDS evaluation, and cloning passed.")

    # ------------------ TEST SUITE 5: EXPORTS (CSV & PDF) ------------------
    print("\n[SUITE 5/6] Running Document Export Engine (CSV & PDF) Tests...")
    visits_for_export = db_reopened.list_visits()
    csv_content = generate_visits_csv(visits_for_export)
    assert "VIS-SUITE-001" in csv_content
    assert "Kamla Devi" in csv_content

    pdf_bytes = generate_visit_pdf(reopened_v)
    assert len(pdf_bytes) > 1000
    assert pdf_bytes.startswith(b"%PDF")
    print("  ✓ CSV streaming and ReportLab clinical PDF generation passed.")

    # ------------------ TEST SUITE 6: FASTAPI REST APIS ------------------
    print("\n[SUITE 6/6] Running FastAPI V2 API Contracts & V1 Compatibility Tests...")
    client = TestClient(app)

    # Health
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "healthy"

    # V2 Beneficiary search
    r = client.post("/api/v1/beneficiaries/search", json={"query": "Aarav"})
    assert r.status_code == 200 and r.json()["status"] == "exact_match"

    # V2 Beneficiary profile
    r = client.get("/api/v1/beneficiaries/BEN-2026-001")
    assert r.status_code == 200 and r.json()["spoken_name"] == "Aarav"

    # V2 Household
    r = client.get("/api/v1/households/HH-RP-014")
    assert r.status_code == 200 and r.json()["head_of_household"] == "Rajesh Sharma"

    # V2 Dynamic Forms
    r = client.get("/api/v1/forms")
    assert r.status_code == 200 and len(r.json()) >= 4

    # V2 Referrals
    r = client.get("/api/v1/referrals")
    assert r.status_code == 200

    # V2 Dashboard Summary
    r = client.get("/api/v1/dashboard/summary")
    assert r.status_code == 200 and "total_visits" in r.json()

    # V2 CSV & PDF Downloads
    r = client.get("/api/v1/exports/visits.csv")
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]

    visits_list = client.get("/api/v1/visits").json()
    if visits_list:
        v_test_id = visits_list[0]["id"]
        r = client.get(f"/api/v1/exports/visits/{v_test_id}.pdf")
        assert r.status_code == 200 and "application/pdf" in r.headers["content-type"]

    # Legacy V1 endpoints
    r = client.get("/api/form")
    assert r.status_code == 200
    r = client.get("/api/languages")
    assert r.status_code == 200
    r = client.get("/api/records")
    assert r.status_code == 200
    print("  ✓ All FastAPI V2 and legacy V1 endpoints verified successfully.")

    # Cleanup temporary test db
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    print("\n" + "=" * 70)
    print("  ALL 6 TEST SUITES EXECUTED AND PASSED (100% SUCCESS RATE)")
    print("=" * 70)


if __name__ == "__main__":
    run_all_tests()

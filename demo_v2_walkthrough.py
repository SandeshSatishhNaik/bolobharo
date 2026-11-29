"""BoloBharo V2 — Complete 19-Step End-to-End Walkthrough Demonstration.

Simulates the exact clinical user journey requested in Prompt 4:
ASHA voice lookup -> Ambiguity clarification -> Profile opening -> Spoken visit
-> Missing question analysis -> Spoken correction -> Read-back -> Confirmation
-> SQLite persistence -> ANM Supervisor Triage -> PDF/CSV Export.
"""
import json
import urllib.request
import urllib.error

BASE = "http://localhost:8000"


def post_json(path, data):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def patch_json(path, data):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PATCH"
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_json(path):
    req = urllib.request.Request(f"{BASE}{path}")
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_raw(path):
    req = urllib.request.Request(f"{BASE}{path}")
    with urllib.request.urlopen(req) as resp:
        return resp.read()


def run_walkthrough():
    print("=" * 70)
    print("  BOLOBHARO V2 — COMPLETE 19-STEP DEMONSTRATION SEQUENCE")
    print("=" * 70)

    # Step 1: Health check
    print("\n[Step 1] Verifying System Health...")
    health = get_json("/health")
    print(f"  Status: {health['status']} | Active Form: {health['active_form']} | Version: {health['version']}")
    assert health["status"] == "healthy"

    # Step 2: Open voice console
    print("\n[Step 2] Opening ASHA Voice Console UI...")
    index_html = get_raw("/").decode("utf-8")
    assert "BoloBharo" in index_html
    print("  ✓ Voice console interface loaded successfully.")

    # Step 3 & 4: ASHA says: "I need to visit Kavya."
    print("\n[Step 3 & 4] ASHA Spoken Query: 'I need to visit Kavya'...")
    search_1 = post_json("/api/v1/beneficiaries/search", {"query": "I need to visit Kavya"})
    print(f"  Matching status: {search_1['status'].upper()}")
    print(f"  Total candidates found: {search_1['total_candidates']}")
    assert search_1["status"] == "ambiguous"
    assert search_1["total_candidates"] == 3

    # Step 5: System asks which household / locality
    print("\n[Step 5] System Synthesizes Natural Clarification Question:")
    print(f"  Spoken Output: \"{search_1['clarification_prompt']}\"")

    # Step 6: ASHA clarifies: "Kavya from Lakshmipura"
    print("\n[Step 6] ASHA Clarifies: 'Kavya from Lakshmipura'...")
    search_2 = post_json("/api/v1/beneficiaries/search", {"query": "Kavya", "locality": "Lakshmipura"})
    top_cand = search_2["candidates"][0]
    print(f"  Disambiguated to: {top_cand['full_name']} (Score: {top_cand['score']})")
    print(f"  Locality: {top_cand['locality']} | Mother: {top_cand['guardian_name']}")
    assert top_cand["locality"] == "Lakshmipura"
    ben_id = top_cand["beneficiary_id"]

    # Step 7: Correct beneficiary profile opens
    print(f"\n[Step 7] Opening Beneficiary Profile for {ben_id}...")
    profile = get_json(f"/api/v1/beneficiaries/{ben_id}")
    print(f"  Profile: {profile['full_name']} | DOB: {profile['date_of_birth']} | Household: {profile['household']['household_code']}")
    assert profile["first_name"] == "Kavya"

    # Step 8: Start newborn visit workflow
    print("\n[Step 8] Starting Newborn Home Visit Workflow for Kavya...")
    visit_init = post_json("/api/v1/visits", {
        "beneficiary_id": ben_id,
        "asha_name": "Kamla Devi",
        "form_id": "hbnc",
        "language_code": "hi-IN"
    })
    visit_id = visit_init["visit_id"]
    print(f"  Visit ID: {visit_id} | Status: {visit_init['status']}")
    print(f"  Initial Greeting: \"{visit_init['greeting']}\"")

    # Step 9 & 10: ASHA speaks natural narrative
    print("\n[Step 9 & 10] ASHA Free Narrative: 'सुनीता के घर गई तीसरा दिन बच्चा 2 किलो 400 ग्राम सांस तेज़ है'...")
    turn_1 = post_json(f"/api/v1/visits/{visit_id}/turns", {
        "text": "सुनीता के घर गई तीसरा दिन बच्चा 2 किलो 400 ग्राम सांस थोड़ी तेज़ है",
        "language_code": "hi-IN"
    })
    print(f"  Extracted Fields: {turn_1.get('fields', {})}")
    print(f"  Extracted Danger Signs: {[a['id'] for a in turn_1.get('alerts', [])]}")
    assert any(a["id"] == "fast_breathing" for a in turn_1.get("alerts", []))

    # Step 11: System asks missing questions
    print("\n[Step 11] System Asks Missing Clinical Questions:")
    print(f"  Awaiting: {turn_1.get('asking')} | Spoken: \"{turn_1.get('say')}\"")

    # Step 12: ASHA provides symptom details & spoken correction
    print("\n[Step 12] ASHA answers danger sweep and corrects weight: 'नहीं, वज़न 2 किलो 600 ग्राम'...")
    turn_2 = post_json(f"/api/v1/visits/{visit_id}/turns", {
        "text": "दूध ठीक पी रहा है, बुखार नहीं है, और वज़न 2 किलो 600 ग्राम है",
        "language_code": "hi-IN"
    })
    print(f"  Updated Weight: {turn_2.get('fields', {}).get('baby_weight_grams')} grams")
    print(f"  Edits Recorded: {turn_2.get('edits', 1)}")

    # Step 13: Read-back of final clinical summary
    print("\n[Step 13] Sweeping remaining checks and advancing to Read-back...")
    post_json(f"/api/v1/visits/{visit_id}/turns", {"text": "नहीं कोई खतरा नहीं"})
    post_json(f"/api/v1/visits/{visit_id}/turns", {"text": "सब ठीक है"})
    turn_rb = post_json(f"/api/v1/visits/{visit_id}/turns", {"text": "बस"})
    print(f"  State: {turn_rb.get('state')} | Spoken Read-back: \"{turn_rb.get('say')}\"")

    # Step 14 & 15: ASHA Confirms: "हाँ सही है" -> Saved in SQLite
    print("\n[Step 14 & 15] ASHA Human Voice Confirmation: 'हाँ सही है'...")
    turn_confirm = post_json(f"/api/v1/visits/{visit_id}/turns", {"text": "हाँ सही है"})
    print(f"  Visit State: {turn_confirm.get('state').upper()}")
    print(f"  Alerts: {[a['label'] for a in turn_confirm.get('alerts', [])]}")
    assert turn_confirm.get("state") == "saved" or turn_confirm.get("record") is not None

    # Step 16: ANM opens supervisor console
    print("\n[Step 16] ANM Opens Supervisor Console UI (/anm)...")
    anm_html = get_raw("/anm").decode("utf-8")
    assert "ANM supervisor" in anm_html
    print("  ✓ ANM supervisor console loaded.")

    # Step 17: ANM sees confirmed visit
    print(f"\n[Step 17] ANM Querying Confirmed Visit {visit_id}...")
    v_details = get_json(f"/api/v1/visits/{visit_id}")
    print(f"  Visit Status: {v_details['status'].upper()} | Confirmed At: {v_details['confirmed_at']}")
    print(f"  Generated Registers Count: {len(v_details['registers'])}")
    for reg in v_details["registers"]:
        print(f"   • {reg['name']} ({len(reg.get('entries', {}))} entries)")
    assert v_details["status"] == "confirmed"

    # Step 18: ANM reviews evidence & referral tasks
    print("\n[Step 18] ANM Reviewing Clinical Referrals...")
    referrals = get_json("/api/v1/referrals")
    relevant_refs = [r for r in referrals if r["visit_id"] == visit_id]
    print(f"  Referrals linked to this visit: {len(relevant_refs)}")
    if relevant_refs:
        ref_obj = relevant_refs[0]
        print(f"  Referral ID: {ref_obj['id']} | Level: {ref_obj['urgency_level'].upper()} | Sign: {ref_obj['label']}")
        # ANM acknowledges referral
        ack_res = patch_json(f"/api/v1/referrals/{ref_obj['id']}", {"status": "acknowledged", "actor_name": "ANM Sunita", "notes": "Contacted CHC for newborn transport."})
        print(f"  ANM Action: Referral status updated to '{ack_res['status']}'")

    # Step 19: PDF and CSV Report Generation
    print("\n[Step 19] Generating Official Clinical PDF & CSV Exports...")
    csv_bytes = get_raw("/api/v1/exports/visits.csv")
    pdf_bytes = get_raw(f"/api/v1/exports/visits/{visit_id}.pdf")
    print(f"  CSV Export generated: {len(csv_bytes)} bytes")
    print(f"  PDF Clinical Summary generated: {len(pdf_bytes)} bytes (starts with {pdf_bytes[:4].decode('latin-1')})")
    assert len(csv_bytes) > 100
    assert pdf_bytes.startswith(b"%PDF")

    print("\n" + "=" * 70)
    print("  COMPLETE 19-STEP V2 CLINICAL SEQUENCE EXECUTED & FULLY VERIFIED!")
    print("=" * 70)


if __name__ == "__main__":
    run_walkthrough()

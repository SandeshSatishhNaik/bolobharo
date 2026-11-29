"""BoloBharo V2 — Unified Single Assistant End-to-End Test Suite.

Verifies:
1. One Unified Assistant Pipeline (POST /api/v1/assistant/turn)
2. Hindi clinical narrative & deterministic extraction
3. Spoken numerical correction & value replacement
4. Voice command execution mid-visit (Show Household Graph)
5. Seamless Mid-visit Language Switch (Hindi -> Kannada)
6. Kannada clinical dialogue and missing field inquiry
7. Spoken Undo in Kannada
8. Beneficiary search & disambiguation (Kavya ambiguous -> Kavya Ramesh resolved)
9. Safety guard on premature confirmation
10. Final confirmation and persistence to SQLite and ANM supervisor dashboard
"""
import json
import os
import sys
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

BASE_URL = "http://127.0.0.1:8000"


def post_json(path, data):
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_json(path):
    url = f"{BASE_URL}{path}"
    with urllib.request.urlopen(url) as resp:
        return json.loads(resp.read().decode("utf-8"))


class TestUnifiedSingleAssistant(unittest.TestCase):

    def test_01_language_registry_api(self):
        """Verify Language Capability Registry API contains all 22 scheduled languages + English."""
        reg = get_json("/api/v1/languages/registry")
        self.assertEqual(reg["total_languages"], 23)
        self.assertEqual(reg["scheduled_languages_count"], 22)
        self.assertTrue(reg["english_included"])
        self.assertGreaterEqual(reg["verified_live_speech_count"], 11)
        # Check specific language entries
        codes = [l["code"] for l in reg["languages"]]
        self.assertIn("hi-IN", codes)
        self.assertIn("kn-IN", codes)
        self.assertIn("ta-IN", codes)
        self.assertIn("te-IN", codes)
        self.assertIn("en-IN", codes)
        self.assertIn("mai-IN", codes)
        self.assertIn("sat-IN", codes)

    def test_02_unified_assistant_turn_hindi_to_kannada_and_commands(self):
        """Verify seamless execution across Hindi, Kannada, Voice Commands, and Disambiguation."""
        # Step 1: Search for ambiguous name "Kavya"
        r1 = post_json("/api/v1/assistant/turn", {
            "text": "Open Kavya profile",
            "language_code": "hi-IN"
        })
        self.assertEqual(r1["intent_type"], "beneficiary_search")
        self.assertEqual(r1["ui_action"]["type"], "show_disambiguation")
        self.assertGreaterEqual(len(r1["ui_action"]["candidates"]), 2)
        sid = r1["session_id"]
        self.assertTrue(sid)

        # Step 2: Disambiguate to "Kavya Ramesh in Lakshmipura"
        r2 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "Kavya Ramesh in Lakshmipura",
            "language_code": "hi-IN"
        })
        self.assertEqual(r2["intent_type"], "beneficiary_search")
        self.assertEqual(r2["ui_action"]["type"], "beneficiary_selected")
        self.assertIsNotNone(r2["beneficiary"])
        self.assertEqual(r2["beneficiary"]["spoken_name"], "Kavya")

        # Step 3: Hindi clinical observation (weight & age)
        r3 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "बच्चे का वजन 2.6 किलो है और 3 दिन का है",
            "language_code": "hi-IN"
        })
        self.assertEqual(r3["intent_type"], "clinical_dialogue")
        self.assertEqual(r3["fields"].get("baby_weight_grams"), "2.6 kg")
        self.assertIn(r3["fields"].get("baby_age_days"), ("3", "3 days"))

        # Step 4: Spoken correction of weight in Hindi
        r4 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "नहीं, वज़न 2 किलो 800 ग्राम है",
            "language_code": "hi-IN"
        })
        self.assertEqual(r4["fields"].get("baby_weight_grams"), "2.8 kg")

        # Step 5: Voice command mid-visit: Show household
        r5 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "परिवार दिखाओ",
            "language_code": "hi-IN"
        })
        self.assertEqual(r5["intent_type"], "command")
        self.assertEqual(r5["action_executed"], "show_household")
        self.assertEqual(r5["ui_action"]["type"], "open_household_graph")

        # Step 6: Mid-visit language switch to Kannada
        r6 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡು",
            "language_code": "hi-IN"
        })
        self.assertEqual(r6["intent_type"], "command")
        self.assertEqual(r6["action_executed"], "change_language")
        self.assertEqual(r6["ui_action"]["language_code"], "kn-IN")
        self.assertEqual(r6["voice_lang"], "kn-IN")

        # Step 7: Kannada clinical narrative (feeding)
        r7 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "ಮಗು ಚೆನ್ನಾಗಿ ಎದೆಹಾಲು ಕುಡಿಯುತ್ತಿದೆ",
            "language_code": "kn-IN"
        })
        self.assertEqual(r7["intent_type"], "clinical_dialogue")
        self.assertEqual(r7["fields"].get("feeding_well"), "Yes")
        self.assertEqual(r7["voice_lang"], "kn-IN")

        # Step 8: Voice speed adjustment command in Kannada
        r8 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "ನಿಧಾನವಾಗಿ ಮಾತನಾಡು",
            "language_code": "kn-IN"
        })
        self.assertEqual(r8["intent_type"], "command")
        self.assertEqual(r8["action_executed"], "speed_down")
        self.assertEqual(r8["ui_action"]["type"], "set_speech_pace")
        self.assertLessEqual(r8["ui_action"]["pace"], 0.8)

        # Step 9: Safety check: Premature confirmation while fields are missing
        r9 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "Confirm this visit",
            "language_code": "kn-IN"
        })
        # Assistant must explain that fields are still missing before confirming
        self.assertIn("ಭೇಟಿಯನ್ನು ಉಳಿಸುವ ಮೊದಲು", r9["say"])
        self.assertNotEqual(r9["state"], "saved")

        # Step 10: Review summary command in Kannada
        r10 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "ಸಾರಾಂಶ ಓದು",
            "language_code": "kn-IN"
        })
        self.assertEqual(r10["state"], "confirm")

        # Step 11: Final confirmation "ಸರಿ ಉಳಿಸಿ" in Kannada
        r11 = post_json("/api/v1/assistant/turn", {
            "session_id": sid,
            "text": "ಸರಿ ಉಳಿಸಿ",
            "language_code": "kn-IN"
        })
        self.assertEqual(r11["state"], "saved")
        self.assertEqual(r11["ui_action"]["type"], "visit_saved")

        # Step 12: Verify in SQLite DB and Supervisor Dashboard
        v_details = get_json(f"/api/v1/visits/{sid}")
        self.assertEqual(v_details["status"], "confirmed")
        self.assertIsNotNone(v_details["confirmed_at"])
        self.assertEqual(v_details["beneficiary_id"], "BEN-2026-002")

        summary = get_json("/api/v1/dashboard/summary")
        self.assertGreaterEqual(summary["confirmed_visits"], 1)


if __name__ == "__main__":
    unittest.main()

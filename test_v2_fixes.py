"""Regression checks for the V2 review fixes: python test_v2_fixes.py"""
import os
import tempfile

os.environ.pop("GEMINI_API_KEY", None)
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "fixes.db")

from fastapi.testclient import TestClient

import backend
import services

C = TestClient(backend.app)
E = backend.LEGACY_ENGINE


def test_two_mother_alerts_make_two_referrals():
    db = backend.db  # seeded, so the visit's foreign keys resolve
    db.create_visit("VIS-aaaa1111", "ASHA", "hbnc", "hi-IN")
    alerts = E.check_rules({"mother_fits": True, "mother_fever": True})
    db.update_visit_turn("VIS-aaaa1111", "", {"mother_fits": True, "mother_fever": True}, [], alerts, [])
    db.confirm_visit("VIS-aaaa1111", [])
    ids = {r["alert_id"] for r in db.list_referrals() if r["visit_id"] == "VIS-aaaa1111"}
    assert ids == {"mother_fits", "mother_fever"}, ids


def test_observations_keep_their_types_after_restart():
    db = backend.db
    db.create_visit("VIS-bbbb2222", "ASHA", "hbnc", "hi-IN")
    db.update_visit_turn("VIS-bbbb2222", "", {"feeding_well": False, "baby_weight_grams": 2100, "mother_name": "Sunita"}, [], [], [])
    obs = db.get_visit("VIS-bbbb2222")["observations"]
    assert obs == {"feeding_well": False, "baby_weight_grams": 2100, "mother_name": "Sunita"}, obs
    assert {a["id"] for a in E.check_rules(obs)} == {"poor_feeding", "low_weight"}


def test_confirm_endpoint_fills_registers():
    regs = backend.build_registers_for_values(E, {"mother_name": "Sunita", "baby_age_days": 3, "baby_weight_grams": 2100})
    hbnc = next(r for r in regs if r["name"] == "HBNC home visit register")
    assert len(hbnc["entries"]) == 3, hbnc


def test_voice_confirm_reads_back_before_saving():
    r = C.post("/api/v1/visits", json={"asha_name": "ASHA", "language_code": "hi-IN"}).json()
    vid = r["visit_id"]
    s = backend.ACTIVE_V2_SESSIONS[vid]["legacy_session"]
    s.values.update({"mother_name": "Sunita", "baby_age_days": 3, "baby_weight_grams": 2100})
    s.values.update({f: False for f in s.missing()})  # remaining required yes/no signs: all normal
    first = C.post(f"/api/v1/visits/{vid}/turns", json={"text": "पक्का करो", "language_code": "hi-IN"}).json()
    assert s.state == "confirm" and not first.get("record"), (s.state, first.get("action"))
    second = C.post(f"/api/v1/visits/{vid}/turns", json={"text": "पक्का करो", "language_code": "hi-IN"}).json()
    assert s.state == "saved" and second.get("record"), s.state


def test_language_switch_after_restart_keeps_values():
    r = C.post("/api/v1/visits", json={"asha_name": "ASHA", "language_code": "hi-IN"}).json()
    vid = r["visit_id"]
    backend.db.update_visit_turn(vid, "", {"baby_weight_grams": 2100}, [], [], [])
    backend.ACTIVE_V2_SESSIONS.pop(vid)  # as after a restart
    C.post(f"/api/v1/visits/{vid}/language", json={"language_code": "kn-IN"})
    assert backend.ACTIVE_V2_SESSIONS[vid]["legacy_session"].values.get("baby_weight_grams") == 2100


def test_offline_voice_is_tried_when_sarvam_cannot_speak():
    saved = services.SARVAM_KEY
    services.SARVAM_KEY = "test-key"
    try:
        assert services.tts_route("hi-IN", True) == "sarvam"
        assert services.tts_route("hi-IN", False) != "sarvam"
    finally:
        services.SARVAM_KEY = saved


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all passed")

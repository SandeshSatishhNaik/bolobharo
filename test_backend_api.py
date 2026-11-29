"""Integration test suite for BoloBharo V2 FastAPI Backend."""
from fastapi.testclient import TestClient
from backend import app


def test_v2_api_suite():
    client = TestClient(app)

    # 1. Health
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "healthy"

    # 2. Beneficiary Search (Exact match Aarav)
    bs = client.post("/api/v1/beneficiaries/search", json={"query": "Aarav"})
    assert bs.status_code == 200
    assert bs.json()["status"] == "exact_match"
    assert bs.json()["top_candidate"]["full_name"] == "Aarav Sharma"

    # 3. Beneficiary Search (Ambiguous Kavya)
    bs_k = client.post("/api/v1/beneficiaries/search", json={"query": "Kavya"})
    assert bs_k.status_code == 200
    assert bs_k.json()["status"] == "ambiguous"
    assert bs_k.json()["total_candidates"] == 3

    # 4. Beneficiary Profile
    bp = client.get("/api/v1/beneficiaries/BEN-2026-001")
    assert bp.status_code == 200
    assert bp.json()["spoken_name"] == "Aarav"
    assert bp.json()["household"]["locality"] == "Purana Gaon"

    # 5. Dynamic Forms
    f_list = client.get("/api/v1/forms")
    assert f_list.status_code == 200
    assert len(f_list.json()) >= 4

    # 6. Create V2 Visit linked to Aarav
    vc = client.post("/api/v1/visits", json={"beneficiary_id": "BEN-2026-001", "language_code": "hi-IN"})
    assert vc.status_code == 201
    v_id = vc.json()["visit_id"]

    # 7. Turn 1 (Utterance)
    vt = client.post(f"/api/v1/visits/{v_id}/turns", json={"text": "तीसरा दिन बच्चा 2 किलो 400 ग्राम सांस तेज़ है"})
    assert vt.status_code == 200
    assert vt.json()["state"] == "ask"

    # 8. Confirm Visit
    v_conf = client.post(f"/api/v1/visits/{v_id}/confirm", json={"actor_name": "Kamla Devi"})
    assert v_conf.status_code == 200
    assert "HBNC home visit register" in v_conf.json()["registers_generated"]

    # 9. Referrals
    refs = client.get("/api/v1/referrals")
    assert refs.status_code == 200
    assert len(refs.json()) >= 1

    # 10. Dashboard Summary
    dash = client.get("/api/v1/dashboard/summary")
    assert dash.status_code == 200
    assert dash.json()["total_visits"] >= 1

    # 11. Exports CSV & PDF
    csv_res = client.get("/api/v1/exports/visits.csv")
    assert csv_res.status_code == 200
    assert "visit_id" in csv_res.text

    pdf_res = client.get(f"/api/v1/exports/visits/{v_id}.pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # 12. Legacy V1 endpoints check
    leg_form = client.get("/api/form")
    leg_langs = client.get("/api/languages")
    leg_recs = client.get("/api/records")
    assert leg_form.status_code == 200
    assert leg_langs.status_code == 200
    assert leg_recs.status_code == 200

    print("ALL FASTAPI V2 AND LEGACY V1 INTEGRATION TESTS PASSED!")


if __name__ == "__main__":
    test_v2_api_suite()

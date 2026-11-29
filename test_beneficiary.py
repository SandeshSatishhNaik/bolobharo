"""Unit and scenario tests for the Beneficiary Intelligence Engine."""
from beneficiary_intelligence import BeneficiaryIntelligenceEngine, VoiceCommandRegistry


def test_scenario_a_exact_match():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    cmd, param = VoiceCommandRegistry.parse("I am visiting baby Aarav today")
    assert cmd == "find_beneficiary"
    assert "aarav" in (param or "").lower()

    res = engine.resolve("Aarav")
    assert res.status == "exact_match"
    assert res.top_candidate is not None
    assert res.top_candidate.beneficiary.id == "BEN-2026-001"
    assert res.top_candidate.beneficiary.first_name == "Aarav"
    assert res.required_action == "open_profile"


def test_scenario_b_multiple_matches_ambiguity():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    res = engine.resolve("Kavya")
    assert res.status == "ambiguous"
    assert res.total_candidates == 3
    assert res.clarification_prompt is not None
    assert "Lakshmipura" in res.clarification_prompt
    assert "Nava Basti" in res.clarification_prompt
    assert res.required_action == "clarify_identity"


def test_scenario_c_no_match():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    res = engine.resolve("Ananya")
    assert res.status == "no_match"
    assert res.top_candidate is None
    assert res.required_action == "register_or_draft"
    assert "No registered beneficiary found" in (res.clarification_prompt or "")


def test_scenario_d_existing_beneficiary_history():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    cmd, param = VoiceCommandRegistry.parse("open Aarav's previous visit")
    assert cmd == "open_previous_visit"

    res = engine.resolve("Aarav")
    assert res.top_candidate is not None
    b = res.top_candidate.beneficiary
    assert len(b.previous_visits) == 1
    assert b.previous_visits[0]["visit_id"] == "VIS-HIST-001"
    assert b.previous_visits[0]["alerts"] == ["fast_breathing"]


def test_scenario_e_location_disambiguation():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    # Query with embedded locality
    res = engine.resolve("Kavya from Lakshmipura")
    # Lakshmipura candidates should rank strictly higher than Nava Basti
    top_c = res.candidates[0]
    assert top_c.beneficiary.locality == "Lakshmipura"

    # Candidate from Nava Basti has lower score
    nava_c = [c for c in res.candidates if c.beneficiary.locality == "Nava Basti"][0]
    assert top_c.score > nava_c.score


def test_indic_script_name_resolution():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    # Devanagari query
    res = engine.resolve("आरव")
    assert res.status == "exact_match"
    assert res.top_candidate.beneficiary.id == "BEN-2026-001"

    # Tamil query for Surya
    res_ta = engine.resolve("சூரியா")
    assert res_ta.status == "exact_match"
    assert res_ta.top_candidate.beneficiary.first_name == "Surya"


def test_phonetic_variation_resolution():
    engine = BeneficiaryIntelligenceEngine.load_synthetic_demo_registry()
    # Arav (single a)
    res = engine.resolve("Arav")
    assert res.top_candidate.beneficiary.id == "BEN-2026-001"

    # Kaavya (double a)
    res_k = engine.resolve("Kaavya")
    assert res_k.total_candidates == 3


if __name__ == "__main__":
    test_scenario_a_exact_match()
    test_scenario_b_multiple_matches_ambiguity()
    test_scenario_c_no_match()
    test_scenario_d_existing_beneficiary_history()
    test_scenario_e_location_disambiguation()
    test_indic_script_name_resolution()
    test_phonetic_variation_resolution()
    print("All Beneficiary Intelligence tests passed successfully!")

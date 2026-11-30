"""Runnable check for the BoloBharo engine: python test_engine.py"""
import os

os.environ.pop("GEMINI_API_KEY", None)  # test the deterministic path only

from engine import Engine, Session

HERE = os.path.dirname(os.path.abspath(__file__))
FORM, LANGS = os.path.join(HERE, "forms", "hbnc.json"), os.path.join(HERE, "languages.json")
E = Engine.load(FORM, LANGS)


def test_devanagari_note():
    v = E.extract("सुनीता के घर गई तीसरा दिन बच्चा 2 किलो 400 ग्राम सांस थोड़ी तेज़ है बुखार नहीं है दूध ठीक से पी रहा है")
    assert v == {"mother_name": "Sunita", "baby_age_days": 3, "baby_weight_grams": 2400,
                 "breathing_fast": True, "fever": False, "feeding_well": True}, v


def test_roman_hinglish_and_number_words():
    v = E.extract("Rekha ke ghar gayi, saatvan din, bachcha do kilo chaar sau gram, doodh kam pi raha, saans theek hai")
    assert v["mother_name"] == "Rekha" and v["baby_age_days"] == 7 and v["baby_weight_grams"] == 2400, v
    assert v["feeding_well"] is False and v["breathing_fast"] is False, v


def test_bare_hundred_means_one_hundred():
    for text in ["बच्चा दो किलो सौ ग्राम का है", "bachcha do kilo sau gram", "baby is two kilo hundred grams"]:
        assert E.extract(text)["baby_weight_grams"] == 2100, (text, E.extract(text))


def test_temperature_and_breath_rate():
    v = E.extract("bukhar hai 101 degree, saans 64 baar")
    assert v["fever"] is True and v["temperature_c"] == 38.3 and v["breaths_per_minute"] == 64, v


def test_many_languages():
    cases = {
        "ta": ("சுனிதா வீட்டுக்குப் போனேன், 3 நாள், குழந்தை 2 கிலோ 400 கிராம், மூச்சு வேகமாக உள்ளது, "
               "காய்ச்சல் இல்லை, பால் சரியாக குடிக்கிறது",
               {"mother_name": "Sunita", "baby_age_days": 3, "baby_weight_grams": 2400,
                "breathing_fast": True, "fever": False, "feeding_well": True}),
        "te": ("రేఖ ఇంటికి వెళ్ళాను, ఏడో రోజు, బిడ్డ 1 కిలో 900 గ్రాములు, జ్వరం లేదు, పాలు తాగడం లేదు, "
               "శ్వాస సాధారణంగా ఉంది",
               {"mother_name": "Rekha", "baby_age_days": 7, "baby_weight_grams": 1900,
                "breathing_fast": False, "fever": False, "feeding_well": False}),
        "bn": ("মীনার বাড়ি গিয়েছিলাম, ৫ দিন, বাচ্চা ২ কেজি ১০০ গ্রাম, শ্বাস দ্রুত, জ্বর নেই, দুধ কম খাচ্ছে",
               {"mother_name": "Meena", "baby_age_days": 5, "baby_weight_grams": 2100,
                "breathing_fast": True, "fever": False, "feeding_well": False}),
        "en": ("Visited Kavita, day 14, baby weighs 3.2 kg, breathing normal, no fever, feeding well",
               {"mother_name": "Kavita", "baby_age_days": 14, "baby_weight_grams": 3200,
                "breathing_fast": False, "fever": False, "feeding_well": True}),
        "ur": ("سنیتا کے گھر گئی، تیسرا دن، بچہ 2 کلو 400 گرام، سانس تیز ہے، بخار نہیں، دودھ ٹھیک پی رہا ہے",
               {"mother_name": "Sunita", "baby_age_days": 3, "baby_weight_grams": 2400,
                "breathing_fast": True, "fever": False, "feeding_well": True}),
        "ml": ("അഞ്ജലിയുടെ വീട്ടിൽ പോയി, 7 ദിവസം, കുഞ്ഞ് 2 കിലോ 800 ഗ്രാം, പനിയില്ല, പാൽ ശരിയായി കുടിക്കുന്നു, "
               "ശ്വാസം സാധാരണ",
               {"mother_name": "Anjali", "baby_age_days": 7, "baby_weight_grams": 2800,
                "breathing_fast": False, "fever": False, "feeding_well": True}),
        "kn": ("ಪೂಜಾ ಅವರ ಮನೆಗೆ ಹೋದೆ, ಮೂರನೇ ದಿನ, ಮಗು 2 ಕಿಲೋ 500 ಗ್ರಾಂ, ಜ್ವರ ಇದೆ, ಹಾಲು ಕುಡಿಯುತ್ತಿಲ್ಲ, ಉಸಿರು ವೇಗವಾಗಿದೆ",
               {"mother_name": "Pooja", "baby_age_days": 3, "baby_weight_grams": 2500,
                "breathing_fast": True, "fever": True, "feeding_well": False}),
        "mr": ("कविताच्या घरी गेले, 3 दिवस, बाळ 2 किलो 300 ग्रॅम, ताप नाही, दूध नीट पिते, श्वास सामान्य",
               {"mother_name": "Kavita", "baby_age_days": 3, "baby_weight_grams": 2300,
                "breathing_fast": False, "fever": False, "feeding_well": True}),
    }
    for lang, (text, want) in cases.items():
        got = E.extract(text)
        assert got == want, (lang, got)


def test_full_dialogue_open_questions_notes_correction_and_alert():
    s = Session(E, "Kamla", "hi-IN")
    r = s.turn("सुनीता के घर गई, तीसरा दिन, बच्चा 2 किलो 400 ग्राम, सांस तेज़ है")
    # One grouped, open question for everything still missing, not a yes/no per item.
    assert r["awaiting"] == "__group__" and r["asking"] == ["feeding_well", "fever"] and "दूध" in r["say"], r
    r = s.turn("दूध तो ठीक से पी रहा है, बुखार नहीं है")
    assert r["awaiting"] == "__group__" and "पसली" in r["say"], r          # danger-sign sweep
    r = s.turn("नहीं, ऐसा कुछ नहीं")
    assert "माँ" in r["say"] and s.values["lethargic"] is False, r          # mother's postnatal check
    r = s.turn("सब ठीक है")
    assert r["state"] == "more" and s.values["mother_bleeding"] is False, r
    r = s.turn("माँ को थोड़ा कमज़ोरी लग रही है और नींद नहीं आती")
    assert r["state"] == "more" and r["notes"], r                        # unplanned detail kept as a note
    r = s.turn("बस")
    assert r["state"] == "confirm" and "2 किलो 400 ग्राम" in r["say"] and "सुनीता" in r["say"], r
    assert "साँस तेज़" in r["say"] and "बाकी सब ठीक" in r["say"] and "नोट" in r["say"], r["say"]
    r = s.turn("नहीं, वज़न 2 किलो 600")
    assert r["state"] == "confirm" and s.values["baby_weight_grams"] == 2600 and s.edits == 1, r
    r = s.turn("हाँ सही है")
    rec = r["record"]
    assert r["state"] == "saved" and [(a["id"], a["level"]) for a in rec["alerts"]] == [("fast_breathing", "urgent")], rec["alerts"]
    assert "तुरंत" in r["say"] and len(rec["registers"]) == 3 and rec["zero_edit"] is False, r["say"]
    assert rec["narrative"].startswith("सुनीता") and len(rec["notes"]) == 1, rec


def finish_quietly(s):
    """Answer the remaining checks with 'all fine' until the 'anything else?' step."""
    for _ in range(4):
        if s.state == "more":
            return
        s.turn("सब ठीक है")


def test_all_fine_answers_the_grouped_questions():
    s = Session(E, "Kamla", "hi-IN")
    r = s.turn("रेखा के घर गई सातवें दिन बच्चा 3 किलो 100 ग्राम")
    assert r["asking"] == ["breathing_fast", "feeding_well", "fever"], r
    finish_quietly(s)
    assert s.state == "more" and s.values["feeding_well"] is True and s.values["navel_pus"] is False, s.values


def test_mother_and_baby_are_told_apart():
    v = E.extract("माँ को बुखार है और ज़्यादा खून जा रहा है, 7 पैड, बच्चे को बुखार नहीं है")
    assert v["mother_fever"] is True and v["mother_bleeding"] is True and v["fever"] is False, v
    assert v["pads_per_day"] == 7, v


def test_danger_sweep_naming_one_sign_clears_the_rest():
    s = Session(E, "Kamla", "hi-IN")
    s.turn("पूजा के घर गई पहले दिन बच्चा 1 किलो 700 ग्राम")
    s.turn("सब ठीक है")
    s.turn("हाँ, पसली चल रही है और पीलिया है")
    assert s.values["chest_indrawing"] is True and s.values["jaundice"] is True and s.values["lethargic"] is False, s.values
    ids = {a["id"]: a["level"] for a in E.check_rules(s.values)}
    assert ids == {"chest_indrawing": "urgent", "very_low_weight": "urgent", "jaundice_refer": "refer"}, ids


def test_new_info_during_readback_is_kept():
    s = Session(E, "Kamla", "hi-IN")
    s.turn("पूजा के घर गई चौथे दिन बच्चा 2 किलो 900 ग्राम")
    finish_quietly(s)
    s.turn("नहीं")                                     # nothing else
    r = s.turn("एक बात और, घर में किसी को खाँसी है")
    assert r["state"] == "confirm" and len(s.notes) == 1, r


def test_tamil_dialogue_speaks_tamil():
    s = Session(E, "Selvi", "ta-IN")
    assert "வணக்கம்" in s.greeting()["say"]
    r = s.turn("சுனிதா வீட்டுக்குப் போனேன், 3 நாள், குழந்தை 2 கிலோ 400 கிராம், மூச்சு வேகமாக உள்ளது")
    assert r["awaiting"] == "__group__" and "பால்" in r["say"], r
    s.turn("பால் நன்றாக குடிக்கிறது, காய்ச்சல் இல்லை")
    r = s.turn("இல்லை")                                # no danger signs
    assert "தாய்" in r["say"], r["say"]
    r = s.turn("எல்லாம் சரி")
    assert r["state"] == "more", r
    r = s.turn("இல்லை")
    assert r["state"] == "confirm" and "சுனிதா" in r["say"] and "2 கிலோ 400 கிராம்" in r["say"], r["say"]
    r = s.turn("ஆம் சரி")
    assert r["state"] == "saved" and "அவசரம்" in r["say"], r["say"]


def test_confusable_saas_is_clarified():
    s = Session(E)
    r = s.turn("मीना के घर गई सातवें दिन बच्चा 1 किलो 900 ग्राम सास तेज़ है")
    assert r["state"] == "clarify", r
    s.turn("सांस")
    assert s.values["breathing_fast"] is True and s.values["baby_weight_grams"] == 1900, s.values
    s.turn("हाँ")      # grouped question answered vaguely -> asks feeding on its own
    s.turn("हाँ")      # feeding well
    s.turn("नहीं")     # no fever
    s.turn("नहीं")     # no danger signs
    s.turn("नहीं")     # mother fine
    s.turn("नहीं")     # nothing else
    rec = s.turn("हाँ")["record"]
    assert {a["id"] for a in rec["alerts"]} == {"fast_breathing", "low_weight"}, rec["alerts"]
    assert rec["zero_edit"] is True


def test_bridged_language_without_and_with_translator():
    s = Session(E, "Asha", "mai-IN")             # Maithili has no built-in pack
    assert s.greeting()["say"].startswith("नमस्ते")   # falls back to Hindi prompts

    fake = {"सुनीताक घर गेलहुँ": "Visited Sunita"}
    tr = lambda text, src, tgt: fake.get(text, f"[{tgt}] {text}")
    E2 = Engine.load(FORM, LANGS, translator=tr)
    s = Session(E2, "Asha", "mai-IN")
    assert s.greeting()["say"].startswith("[mai-IN] Hello")
    s.turn("सुनीताक घर गेलहुँ")
    assert s.values.get("mother_name") == "Sunita", s.values


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("all passed")

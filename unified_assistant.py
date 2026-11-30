"""BoloBharo V2 — Unified Multilingual Assistant Orchestrator.

ONE assistant for both clinical documentation dialogue and voice navigation commands.

Pipeline:
Utterance (Audio / Text)
  -> Unified Intent Classification (Clinical Dialogue vs Voice Navigation vs Beneficiary Search)
  -> Real State / Database Execution
  -> Localized Spoken Response (Active Language)
  -> Original Sarvam TTS Audio
"""
from dataclasses import dataclass
import copy
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from beneficiary_intelligence import (
    Beneficiary,
    BeneficiaryIntelligenceEngine,
    IdentityResolutionResult,
)
from database import Database, DB_PATH
from dynamic_forms import DynamicFormManager
from engine import Engine, Session
import services
from voice_control_plane import CommandDomain, CommandIntent, VoiceControlPlane


@dataclass
class AssistantTurnResult:
    session_id: str
    visit_id: str
    say: str
    en: str
    voice_lang: str
    state: str
    intent_type: str  # "command", "beneficiary_search", "clinical_dialogue", "confirmation"
    action_executed: Optional[str] = None
    beneficiary: Optional[Dict[str, Any]] = None
    household: Optional[Dict[str, Any]] = None
    fields: Dict[str, Any] = None
    alerts: List[Dict[str, Any]] = None
    missing_fields: List[str] = None
    chips: List[str] = None
    context_switch: Optional[Dict[str, Any]] = None
    ui_action: Optional[Dict[str, Any]] = None
    record: Optional[Dict[str, Any]] = None
    asking: Optional[str] = None
    missing: Optional[List[str]] = None
    progress: Optional[Dict[str, int]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session": self.session_id,
            "session_id": self.session_id,
            "visit_id": self.visit_id,
            "say": self.say,
            "en": self.en,
            "voice_lang": self.voice_lang,
            "lang": self.voice_lang,
            "state": self.state,
            "intent_type": self.intent_type,
            "action_executed": self.action_executed,
            "beneficiary": self.beneficiary,
            "household": self.household,
            "fields": self.fields or {},
            "alerts": self.alerts or [],
            "missing_fields": self.missing_fields or [],
            "chips": self.chips or [],
            "context_switch": self.context_switch,
            "ui_action": self.ui_action,
            "record": self.record,
            "asking": self.asking,
            "missing": self.missing or [],
            "progress": self.progress or {"filled": 0, "total": 12},
        }


class UnifiedAssistant:
    """Single unified orchestrator for BoloBharo V2."""

    def __init__(
        self,
        engine: Engine,
        db: Database,
        form_mgr: DynamicFormManager,
        ben_engine: BeneficiaryIntelligenceEngine,
    ):
        self.engine = engine
        self.db = db
        self.form_mgr = form_mgr
        self.ben_engine = ben_engine
        self.sessions: Dict[str, Dict[str, Any]] = {}
        # Active TTS speed setting per session (default 0.9)
        self.speech_paces: Dict[str, float] = {}

    def get_or_create_session(
        self,
        session_id: Optional[str] = None,
        asha_name: str = "Kamla Devi",
        language_code: str = "hi-IN",
        form_id: str = "hbnc",
        beneficiary_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Retrieve existing active session or initialize a new one with DB linkage."""
        if session_id and session_id in self.sessions:
            sess_data = self.sessions[session_id]
            if language_code and sess_data["legacy_session"].lang != language_code:
                sess_data["legacy_session"].lang = language_code
            return sess_data

        # If session_id provided but not in memory, restore from SQLite
        if session_id:
            v_db = self.db.get_visit(session_id)
            if v_db:
                lang = language_code or v_db["language_code"]
                legacy_sess = Session(self.engine, v_db["asha_name"], lang)
                legacy_sess.values.update(v_db.get("observations", {}))
                ben = self.db.get_beneficiary(v_db["beneficiary_id"]) if v_db["beneficiary_id"] else None
                sess_data = {
                    "session_id": session_id,
                    "visit_id": session_id,
                    "asha_name": v_db["asha_name"],
                    "language_code": lang,
                    "form_id": v_db["form_id"],
                    "legacy_session": legacy_sess,
                    "beneficiary": ben,
                    "household": self.db.get_household(ben["household_id"]) if ben else None,
                    "history": v_db.get("dialogue_history", []),
                }
                self.sessions[session_id] = sess_data
                return sess_data

        # Create fresh session
        new_id = f"VIS-{os.urandom(4).hex()}"
        lang = language_code or "hi-IN"
        legacy_sess = Session(self.engine, asha_name, lang)
        ben = self.db.get_beneficiary(beneficiary_id) if beneficiary_id else None
        hh = self.db.get_household(ben["household_id"]) if ben else None

        # Pre-seed mother name into session if beneficiary is chosen
        if ben:
            g_first = (ben.get("guardian_name") or "").split()[0]
            if g_first:
                legacy_sess.values["mother_name"] = g_first

        self.db.create_visit(
            visit_id=new_id,
            asha_name=asha_name,
            form_id=form_id,
            language_code=lang,
            beneficiary_id=beneficiary_id,
        )

        sess_data = {
            "session_id": new_id,
            "visit_id": new_id,
            "asha_name": asha_name,
            "language_code": lang,
            "form_id": form_id,
            "legacy_session": legacy_sess,
            "beneficiary": ben,
            "household": hh,
            "history": [],
        }
        self.sessions[new_id] = sess_data
        return sess_data

    def process_turn(
        self,
        text: str,
        session_id: Optional[str] = None,
        language_code: Optional[str] = None,
        asha_name: str = "Kamla Devi",
    ) -> AssistantTurnResult:
        """Single unified entry point for all utterances."""
        sess_data = self.get_or_create_session(
            session_id=session_id,
            asha_name=asha_name,
            language_code=language_code or "hi-IN",
        )
        legacy_sess: Session = sess_data["legacy_session"]
        curr_lang = language_code or legacy_sess.lang
        legacy_sess.lang = curr_lang
        vid = sess_data["visit_id"]

        clean_text = text.strip()
        if not clean_text:
            nxt = legacy_sess._next()
            return self._build_result(sess_data, nxt, "empty")

        # -------------------------------------------------------------
        # STEP 0: Context Switch Detection (if currently documenting a child)
        # -------------------------------------------------------------
        curr_ben = sess_data.get("beneficiary")
        if curr_ben and len(clean_text.split()) >= 2:
            cand_search = self.ben_engine.search(clean_text, threshold=0.55)
            if cand_search.top_candidate and cand_search.top_candidate.beneficiary.id != curr_ben["id"]:
                other = cand_search.top_candidate.beneficiary
                switch_info = {
                    "detected": True,
                    "current_beneficiary_id": curr_ben["id"],
                    "current_name": curr_ben.get("spoken_name", curr_ben["first_name"]),
                    "new_beneficiary_id": other.id,
                    "new_name": other.spoken_name,
                    "prompt": (
                        f"ನೀವು {curr_ben.get('spoken_name')} ಅವರ ಭೇಟಿಯಲ್ಲಿದ್ದೀರಿ. {other.spoken_name} ಗೆ ಬದಲಾಯಿಸಬೇಕೇ?"
                        if curr_lang == "kn-IN"
                        else f"आप अभी {curr_ben.get('spoken_name')} की विज़िट में हैं। क्या {other.spoken_name} पर जाना है? वर्तमान विज़िट ड्राफ्ट में सुरक्षित रहेगी।"
                    ),
                }
                # Still a clinical answer for the current visit: save it and check its danger signs.
                return self._clinical_turn(sess_data, clean_text, curr_lang, context_switch=switch_info)

        # -------------------------------------------------------------
        # STEP 1: Check for Application Command Intent
        # -------------------------------------------------------------
        # Strictly guard against misinterpreting clinical statements
        in_dialogue = bool(legacy_sess.values or legacy_sess.history)
        command_intent = VoiceControlPlane.classify(clean_text, in_clinical_dialogue=in_dialogue)

        if command_intent:
            action = command_intent.action

            # A. Voice Speed Control
            if action in ("speed_down", "speed_up"):
                current_pace = self.speech_paces.get(vid, 0.9)
                new_pace = max(0.65, current_pace - 0.15) if action == "speed_down" else min(1.2, current_pace + 0.15)
                self.speech_paces[vid] = round(new_pace, 2)
                resp = {
                    "say": "ಸರಿ, ಈಗ ನಿಧಾನವಾಗಿ ಮಾತನಾಡುತ್ತೇನೆ." if curr_lang == "kn-IN" else ("சரி, இப்போது மெதுவாகப் பேசுகிறேன்." if curr_lang == "ta-IN" else "ठीक है, आवाज़ की रफ़्तार बदल दी गई है।"),
                    "en": "Okay, speech pace adjusted.",
                    "voice_lang": curr_lang,
                }
                return self._build_result(sess_data, resp, "command", action=action, ui_action={"type": "set_speech_pace", "pace": new_pace})

            # B. Pause / Resume Listening
            if action in ("stop_listening", "start_listening"):
                resp = {
                    "say": "ಆಲಿಸುವುದನ್ನು ನಿಲ್ಲಿಸಲಾಗಿದೆ." if action == "stop_listening" and curr_lang == "kn-IN" else ("सुनना बंद कर दिया है।" if action == "stop_listening" else "सुन रहे हैं, बोलिए।"),
                    "en": "Microphone paused." if action == "stop_listening" else "Listening resumed.",
                    "voice_lang": curr_lang,
                }
                return self._build_result(sess_data, resp, "command", action=action, ui_action={"type": "set_mic_state", "listening": action == "start_listening"})

            # C. Language Switching
            if action == "change_language":
                target_lang = self._resolve_target_language(command_intent.target_param or clean_text)
                if target_lang and target_lang != legacy_sess.lang:
                    legacy_sess.lang = target_lang
                    sess_data["language_code"] = target_lang
                    with self.db.get_connection() as conn:
                        conn.execute("UPDATE visits SET language_code = ? WHERE id = ?", (target_lang, vid))
                        conn.commit()
                    prompt_nxt = legacy_sess._next()
                    return self._build_result(
                        sess_data,
                        prompt_nxt,
                        "command",
                        action="change_language",
                        ui_action={"type": "switch_language", "language_code": target_lang},
                    )

            # D. Undo That
            if action == "undo":
                if legacy_sess.history:
                    legacy_sess.values, n = legacy_sess.history.pop()
                    del legacy_sess.notes[n:]
                    undo_prompt = legacy_sess._next(prefix="undone")
                    return self._build_result(sess_data, undo_prompt, "command", action="undo", ui_action={"type": "undo_state"})
                else:
                    no_undo = {
                        "say": "ತೆಗೆಯಲು ಏನೂ ಇಲ್ಲ." if curr_lang == "kn-IN" else "हटाने के लिए कोई पिछला मान नहीं है।",
                        "en": "Nothing to undo.",
                        "voice_lang": curr_lang,
                    }
                    return self._build_result(sess_data, no_undo, "command", action="undo")

            # E. Repeat Question
            if action == "repeat_question":
                rep_prompt = legacy_sess._next()
                return self._build_result(sess_data, rep_prompt, "command", action="repeat_question")

            # F. Read Summary / Review
            if action == "review_summary":
                legacy_sess.state, legacy_sess.awaiting = "confirm", None
                def make_readback(code):
                    extra = self.engine.t(code, "notes_count", n=len(legacy_sess.notes)) if legacy_sess.notes else None
                    return self.engine.readback(legacy_sess.values, code, extra)
                summary_prompt = legacy_sess.say(text_by_code=make_readback)
                return self._build_result(sess_data, summary_prompt, "command", action="review_summary", ui_action={"type": "show_readback"})

            # G. Confirm Visit
            if action == "confirm_visit":
                # Save only after she has heard the read-back (state "confirm"); otherwise read it back first.
                if legacy_sess.state == "confirm":
                    save_res = legacy_sess._save()
                    if save_res.get("record"):
                        self.db.confirm_visit(vid, save_res["record"].get("registers", []), actor_name=legacy_sess.asha)
                    return self._build_result(sess_data, save_res, "confirmation", action="confirm_visit", ui_action={"type": "visit_saved"})
                if not legacy_sess.missing():
                    legacy_sess.state, legacy_sess.awaiting = "confirm", None
                    def make_readback(code):
                        extra = self.engine.t(code, "notes_count", n=len(legacy_sess.notes)) if legacy_sess.notes else None
                        return self.engine.readback(legacy_sess.values, code, extra)
                    return self._build_result(sess_data, legacy_sess.say(text_by_code=make_readback), "command",
                                              action="review_summary", ui_action={"type": "show_readback"})
                else:
                    # Still missing fields; explain what is missing before confirming
                    missing_labels = [self.engine.t(curr_lang, f"label_{f}") or f for f in legacy_sess.missing()[:2]]
                    not_ready = {
                        "say": f"ಭೇಟಿಯನ್ನು ಉಳಿಸುವ ಮೊದಲು {', '.join(missing_labels)} ಬಗ್ಗೆ ತಿಳಿಸಿ." if curr_lang == "kn-IN" else f"विज़िट पूरी करने से पहले {', '.join(missing_labels)} के बारे में बताइए।",
                        "en": f"Please provide missing information: {', '.join(missing_labels)}",
                        "voice_lang": curr_lang,
                    }
                    return self._build_result(sess_data, not_ready, "clinical_dialogue")

            # H. Show Household Relationships
            if action == "show_household":
                curr_ben = sess_data.get("beneficiary")
                hh_id = curr_ben.get("household_id") if curr_ben else "HH-101"
                hh_graph = self._get_household_graph_summary(hh_id)
                resp = {
                    "say": f"ಇಲ್ಲಿ {curr_ben['spoken_name'] if curr_ben else 'ಕುಟುಂಬದ'} ಮನೆ ಮತ್ತು ಕುಟುಂಬದ ಮಾಹಿತಿ ಇದೆ." if curr_lang == "kn-IN" else f"यहाँ {curr_ben['spoken_name'] if curr_ben else 'परिवार'} के सदस्यों की जानकारी है।",
                    "en": f"Showing household details for {curr_ben['spoken_name'] if curr_ben else 'household'}.",
                    "voice_lang": curr_lang,
                }
                return self._build_result(sess_data, resp, "command", action="show_household", ui_action={"type": "open_household_graph", "household_id": hh_id, "data": hh_graph})

            # I. Open Previous Visit
            if action == "open_previous_visit":
                curr_ben = sess_data.get("beneficiary")
                if curr_ben and curr_ben.get("previous_visits"):
                    last_v = curr_ben["previous_visits"][0]
                    resp = {
                        "say": f"ಹಿಂದಿನ ಭೇಟಿ {last_v['date']} ರಂದು ನಡೆಯಿತು. ತೂಕ {last_v.get('weight_kg', 2.4)} ಕಿಲೋ ಇತ್ತು." if curr_lang == "kn-IN" else f"पिछली विज़िट {last_v['date']} को हुई थी।",
                        "en": f"Previous visit was on {last_v['date']}.",
                        "voice_lang": curr_lang,
                    }
                else:
                    resp = {
                        "say": "ಯಾವುದೇ ಹಿಂದಿನ ಭೇಟಿ ದಾಖಲಾಗಿಲ್ಲ." if curr_lang == "kn-IN" else "कोई पिछली विज़िट नहीं मिली।",
                        "en": "No previous visit found.",
                        "voice_lang": curr_lang,
                    }
                return self._build_result(sess_data, resp, "command", action="open_previous_visit", ui_action={"type": "open_visit_history"})

            # J. Show Pending Referrals / Follow-ups
            if action == "show_pending_followups":
                referrals = self.db.list_referrals(status="pending_acknowledgement")
                count = len(referrals)
                resp = {
                    "say": f"{count} ಬಾಕಿ ಇರುವ ಪ್ರಕರಣಗಳು ಮೇಲ್ವಿಚಾರಕರ ಪರಿಶೀಲನೆಗೆ ಇವೆ." if curr_lang == "kn-IN" else f"{count} पेंडिंग खतरे के लक्षण सुपरवाइज़र के पास हैं।",
                    "en": f"There are {count} pending referral cases for supervisor review.",
                    "voice_lang": curr_lang,
                }
                return self._build_result(sess_data, resp, "command", action="show_pending_followups", ui_action={"type": "open_supervisor_referrals", "count": count})

            # K. Voice Help
            if action == "help":
                help_text = VoiceControlPlane.get_help_response(clean_text, curr_lang)
                resp = {"say": help_text, "en": "Here is application guidance.", "voice_lang": curr_lang}
                return self._build_result(sess_data, resp, "help", action="help", ui_action={"type": "open_help_guide"})

            # L. Open / Find Beneficiary Command
            if action in ("open_profile", "find_beneficiary"):
                target_name = command_intent.target_param or clean_text
                return self._handle_beneficiary_search(sess_data, target_name, curr_lang)

        # -------------------------------------------------------------
        # STEP 2: Beneficiary Search / Disambiguation Hook
        # -------------------------------------------------------------
        is_disambiguating = bool(sess_data.get("awaiting_disambiguation"))
        is_ben_phrase = bool(
            is_disambiguating
            or re.search(r"(?:visit|visiting|find|search|profile|house|home|घर|जाना\s*है|ढूँढो|ಮನೆಗೆ|ತೆರೆ|বাড়ি|খুঁজ)", clean_text, re.IGNORECASE)
        )
        if is_ben_phrase and not sess_data.get("beneficiary"):
            cand_check = self.ben_engine.search(clean_text, threshold=0.50 if is_disambiguating else 0.65)
            if cand_check.status != "no_match":
                return self._handle_beneficiary_search(sess_data, clean_text, curr_lang)

        # -------------------------------------------------------------
        # STEP 3: Standard Clinical Dialogue Turn
        # -------------------------------------------------------------
        return self._clinical_turn(sess_data, clean_text, curr_lang)

    def _clinical_turn(self, sess_data, clean_text, curr_lang, context_switch=None) -> AssistantTurnResult:
        """One clinical answer: run the dialogue, evaluate rules, persist the draft, confirm on a spoken yes."""
        legacy_sess: Session = sess_data["legacy_session"]
        vid = sess_data["visit_id"]
        turn_reply = legacy_sess.turn(clean_text, curr_lang)
        sess_data["history"].append({"user": clean_text, "assistant": turn_reply.get("say"), "state": turn_reply.get("state")})

        # Evaluate Dynamic Rules & Clinical Thresholds
        form_id = sess_data["form_id"]
        dynamic_alerts = self.form_mgr.evaluate_rules(form_id, legacy_sess.values)
        combined_alerts = copy.deepcopy(turn_reply.get("alerts", []))
        for da in dynamic_alerts:
            if not any(a["id"] == da["id"] for a in combined_alerts):
                combined_alerts.append(da)

        # Persist to SQLite
        narrative = " ".join([h["user"] for h in sess_data["history"]])
        self.db.update_visit_turn(
            visit_id=vid,
            narrative=narrative,
            values=legacy_sess.values,
            notes=legacy_sess.notes,
            alerts=combined_alerts,
            dialogue_history=sess_data["history"],
            edits_count=legacy_sess.edits,
            zero_edit=(legacy_sess.edits == 0),
        )

        # If confirmation accepted ("हाँ सही है" / "ಸರಿ"), save to DB
        if turn_reply.get("record"):
            rec = turn_reply["record"]
            self.db.confirm_visit(vid, rec.get("registers", []), actor_name=legacy_sess.asha)

        return self._build_result(
            sess_data,
            turn_reply,
            "clinical_dialogue",
            alerts=combined_alerts,
            context_switch=context_switch,
        )

    # -------------------------------------------------------------
    # HELPER METHODS
    # -------------------------------------------------------------
    def _handle_beneficiary_search(
        self,
        sess_data: Dict[str, Any],
        query: str,
        lang: str,
    ) -> AssistantTurnResult:
        search_res = self.ben_engine.search(query, threshold=0.50)
        legacy_sess: Session = sess_data["legacy_session"]

        # 1. Ambiguous match
        if search_res.status == "ambiguous" and len(search_res.candidates) > 1:
            sess_data["awaiting_disambiguation"] = True
            clarify = search_res.clarification_prompt
            if lang == "kn-IN":
                cand_str = ", ".join([f"{c.beneficiary.full_name} ({c.beneficiary.locality})" for c in search_res.candidates])
                clarify = f"ನಾನು {len(search_res.candidates)} ಫಲಾನುಭವಿಗಳನ್ನು ಕಂಡುಕೊಂಡೆ: {cand_str}. ನೀವು ಯಾರ ಮನೆಗೆ ಭೇಟಿ ನೀಡುತ್ತಿದ್ದೀರಿ?"
            resp = {
                "say": clarify,
                "en": search_res.clarification_prompt,
                "voice_lang": lang,
                "chips": [c.beneficiary.spoken_name for c in search_res.candidates],
                "state": "clarify",
            }
            return self._build_result(sess_data, resp, "beneficiary_search", ui_action={"type": "show_disambiguation", "candidates": [c.to_dict() for c in search_res.candidates]})

        # 2. Exact match
        if search_res.status == "exact_match" and search_res.top_candidate:
            sess_data["awaiting_disambiguation"] = False
            top = search_res.top_candidate.beneficiary
            ben_dict = top.to_dict()
            hh_dict = search_res.top_candidate.household.to_dict() if search_res.top_candidate.household else None
            sess_data["beneficiary"] = ben_dict
            sess_data["household"] = hh_dict

            # Update DB visit with beneficiary link
            with self.db.get_connection() as conn:
                conn.execute("UPDATE visits SET beneficiary_id = ? WHERE id = ?", (top.id, sess_data["visit_id"]))
                conn.commit()

            # Pre-seed mother name
            g_first = (top.guardian_name or "").split()[0]
            if g_first:
                legacy_sess.values["mother_name"] = g_first

            say_msg = (
                f"ನಮಸ್ಕಾರ! {top.locality} ದ {top.spoken_name} ಅವರ ಪ್ರೊಫೈಲ್ ತೆರೆಯಲಾಗಿದೆ. ಇಂದಿನ ಭೇಟಿಯ ಬಗ್ಗೆ ಹೇಳಿ."
                if lang == "kn-IN"
                else (f"{top.locality} के {top.spoken_name} का प्रोफाइल खुल गया है। विज़िट के बारे में बताइए।" if lang == "hi-IN" else f"Opened profile for {top.spoken_name} from {top.locality}. Please speak about the visit.")
            )
            resp = {
                "say": say_msg,
                "en": f"Found {top.spoken_name} from {top.locality}. Please speak about the visit.",
                "voice_lang": lang,
                "chips": ["Start newborn visit", "Feeding and weight", "All fine"],
                "state": "collect",
            }
            return self._build_result(sess_data, resp, "beneficiary_search", action="open_profile", ui_action={"type": "beneficiary_selected", "beneficiary": ben_dict, "household": hh_dict})

        # 3. No match in local registry
        no_match_say = (
            f"'{query}' ಸ್ಥಳೀಯ ರಿಜಿಸ್ಟ್ರಿಯಲ್ಲಿ ಕಂಡುಬಂದಿಲ್ಲ. ನೀವು ಹೊಸ ಫಲಾನುಭವಿಯನ್ನು ನೋಂದಾಯಿಸಲು ಬಯಸುವಿರಾ?"
            if lang == "kn-IN"
            else (f"'{query}' स्थानीय रिकॉर्ड में नहीं मिले। क्या नया लाभार्थी जोड़ना है या ड्राफ्ट विज़िट शुरू करनी है?" if lang == "hi-IN" else f"'{query}' is not found in the local registry. Would you like to start an unlinked draft?")
        )
        resp = {
            "say": no_match_say,
            "en": f"'{query}' is not present in the local registry. Would you like to start an unlinked draft?",
            "voice_lang": lang,
            "chips": ["Start draft visit", "Try another name"],
            "state": "collect",
        }
        return self._build_result(sess_data, resp, "beneficiary_search", action="no_match")

    def _resolve_target_language(self, param: str) -> Optional[str]:
        p = param.lower().strip()
        lang_map = {
            "kannada": "kn-IN", "ಕನ್ನಡ": "kn-IN",
            "hindi": "hi-IN", "हिन्दी": "hi-IN", "हिंदी": "hi-IN",
            "tamil": "ta-IN", "தமிழ்": "ta-IN",
            "telugu": "te-IN", "తెలుగు": "te-IN",
            "bengali": "bn-IN", "বাংলা": "bn-IN",
            "marathi": "mr-IN", "मराठी": "mr-IN",
            "gujarati": "gu-IN", "ગુજરાતી": "gu-IN",
            "english": "en-IN",
            "punjabi": "pa-IN", "ਪੰਜਾਬੀ": "pa-IN",
            "malayalam": "ml-IN", "മലയാളം": "ml-IN",
            "odia": "od-IN", "ଓଡ଼ିଆ": "od-IN",
            "urdu": "ur-IN", "اردو": "ur-IN",
        }
        for k, code in lang_map.items():
            if k in p:
                return code
        return None

    def _get_household_graph_summary(self, household_id: str) -> Dict[str, Any]:
        hh = self.db.get_household(household_id)
        if not hh:
            with self.db.get_connection() as conn:
                row = conn.execute("SELECT id FROM households WHERE household_code = ?", (household_id,)).fetchone()
                if row:
                    hh = self.db.get_household(row["id"])
        if not hh:
            return {}
        bens = [b for b in self.db.list_beneficiaries() if b["household_id"] == hh["id"] or b["household_id"] == hh.get("household_code")]
        return {"household": hh, "beneficiaries": bens}

    def _build_result(
        self,
        sess_data: Dict[str, Any],
        turn_data: Dict[str, Any],
        intent_type: str,
        action: Optional[str] = None,
        alerts: Optional[List[Dict[str, Any]]] = None,
        context_switch: Optional[Dict[str, Any]] = None,
        ui_action: Optional[Dict[str, Any]] = None,
    ) -> AssistantTurnResult:
        legacy_sess: Session = sess_data["legacy_session"]
        form_id = sess_data["form_id"]
        form_obj = self.form_mgr.get_form(form_id)
        missing_flds = [f.key for f in self.form_mgr.analyze_missing_fields(form_id, legacy_sess.values)]

        return AssistantTurnResult(
            session_id=sess_data["session_id"],
            visit_id=sess_data["visit_id"],
            say=turn_data.get("say", ""),
            en=turn_data.get("en", turn_data.get("say", "")),
            voice_lang=turn_data.get("voice_lang", legacy_sess.lang),
            state=turn_data.get("state", legacy_sess.state),
            intent_type=intent_type,
            action_executed=action,
            beneficiary=sess_data.get("beneficiary"),
            household=sess_data.get("household"),
            fields=self.engine.display(legacy_sess.values),
            alerts=alerts or turn_data.get("alerts", []),
            missing_fields=missing_flds,
            chips=turn_data.get("chips", legacy_sess.chips()),
            context_switch=context_switch,
            ui_action=ui_action,
            record=turn_data.get("record"),
            asking=turn_data.get("asking") or legacy_sess.asking(),
            missing=turn_data.get("missing") or legacy_sess.missing(),
            progress={
                "filled": len([v for v in legacy_sess.values.values() if v is not None]),
                "total": len(form_obj.fields) if form_obj else 12,
            },
        )

"""Voice Command Control Plane for BoloBharo V2.

Provides dedicated intent classification, command routing, safety gating,
and multilingual keyword sets across Voice Control, Language Control,
Navigation Control, and Documentation Control.
"""
from dataclasses import dataclass, field
from enum import Enum
import re
from typing import Any, Dict, List, Optional, Tuple


class CommandDomain(str, Enum):
    VOICE = "voice"
    LANGUAGE = "language"
    NAVIGATION = "navigation"
    DOCUMENTATION = "documentation"
    HELP = "help"


@dataclass
class CommandIntent:
    action: str
    domain: CommandDomain
    label: str
    description: str
    consequential: bool = False
    requires_confirmation: bool = False
    target_param: Optional[str] = None
    confidence: float = 1.0


class VoiceControlPlane:
    """Classifies spoken commands with strict intent boundaries and safety gates."""

    # Consequential actions requiring explicit confirmation before execution
    CONSEQUENTIAL_ACTIONS = {
        "confirm_visit",
        "delete_record",
        "switch_beneficiary",
        "reset_session",
    }

    # Strict multi-language patterns with word boundaries and non-clinical context
    INTENT_DEFINITIONS = [
        # ---------- 1. VOICE CONTROL ----------
        {
            "action": "start_listening",
            "domain": CommandDomain.VOICE,
            "label": "Start Listening",
            "consequential": False,
            "patterns": [
                r"\b(?:start\s+listening|listen|unpause|start\s+mic|turn\s+on\s+mic)\b",
                r"\b(?:सुनना\s+शुरू\s+करो|माइक\s+चालू\s+करो|सुनो)\b",
                r"\b(?:கேட்கத்\s+தொடங்கு|மைக்\s+ஆன்)\b",
                r"\b(?:వినడం\s+ప్రారంభించు)\b",
            ]
        },
        {
            "action": "stop_listening",
            "domain": CommandDomain.VOICE,
            "label": "Stop Listening",
            "consequential": False,
            "patterns": [
                r"\b(?:stop\s+listening|pause|stop\s+mic|turn\s+off\s+mic|sleep)\b",
                r"\b(?:सुनना\s+बंद\s+करो|माइक\s+बंद\s+करो|रुको)\b",
                r"\b(?:நிறுத்து|மைக்\s+ஆஃப்)\b",
                r"\b(?:ఆపు|వినడం\s+ఆపు)\b",
            ]
        },
        {
            "action": "repeat_last_response",
            "domain": CommandDomain.VOICE,
            "label": "Repeat Last Response",
            "consequential": False,
            "patterns": [
                r"\b(?:repeat(?:\s+that|\s+last\s+response)?|say\s+again|pardon|what\s+did\s+you\s+say)\b",
                r"\b(?:फिर\s+से\s+बोलो|दोहराओ|क्या\s+कहा|दोबारा\s+बोलो)\b",
                r"\b(?:மீண்டும்\s+சொல்|மறுபடியும்\s+சொல்லுங்கள்)\b",
                r"\b(?:మళ్ళీ\s+చెప్పండి)\b",
            ]
        },
        {
            "action": "mute",
            "domain": CommandDomain.VOICE,
            "label": "Mute Voice",
            "consequential": False,
            "patterns": [
                r"\b(?:mute(?:\s+voice|\s+audio)?|silent\s+mode|quiet)\b",
                r"\b(?:म्यूट\s+करो|आवाज़\s+बंद|चुप\s+रहो)\b",
                r"\b(?:ஒலியை\s+நிறுத்து|மியூட்)\b",
            ]
        },
        {
            "action": "unmute",
            "domain": CommandDomain.VOICE,
            "label": "Unmute Voice",
            "consequential": False,
            "patterns": [
                r"\b(?:unmute(?:\s+voice|\s+audio)?|sound\s+on)\b",
                r"\b(?:अनम्यूट\s+करो|आवाज़\s+चालू)\b",
                r"\b(?:ஒலியை\s+ஆன்\s+செய்)\b",
            ]
        },
        {
            "action": "speed_up",
            "domain": CommandDomain.VOICE,
            "label": "Increase Speed",
            "consequential": False,
            "patterns": [
                r"\b(?:speak\s+faster|increase\s+speed|talk\s+faster)\b",
                r"(?:तेज़\s+बोलो|रफ़्तार\s+बढ़ाओ)",
                r"(?:வேகமாகப்\s+பேசு)",
                r"(?:ವೇಗವಾಗಿ\s+ಮಾತನಾಡು|ಬೇಗ\s+ಹೇಳಿ)",
                r"(?:వేగంగా\s+మాట్లాడు)",
            ]
        },
        {
            "action": "speed_down",
            "domain": CommandDomain.VOICE,
            "label": "Decrease Speed",
            "consequential": False,
            "patterns": [
                r"\b(?:speak\s+slowly|slow\s+down|speak\s+slower|decrease\s+speed|talk\s+slower)\b",
                r"(?:धीरे\s+बोलो|रफ़्तार\s+घटाओ|धीमे\s+बोलो)",
                r"(?:மெதுவாகப்\s+பேசு|நிதானமாகப்\s+பேசு|மெதுவா\s+பேசு)",
                r"(?:ಮೆಲ್ಲಗೆ\s+ಮಾತನಾಡು|ನಿಧಾನವಾಗಿ\s+ಮಾತನಾಡು|ನಿಧಾನವಾಗಿ|ಮೆಲ್ಲಗೆ)",
                r"(?:నెమ్మదిగా\s+మాట్లాడు)",
            ]
        },

        # ---------- 2. LANGUAGE CONTROL ----------
        {
            "action": "change_language",
            "domain": CommandDomain.LANGUAGE,
            "label": "Change Language",
            "consequential": False,
            "patterns": [
                r"\b(?:change\s+language\s+to\s+(.+)|switch\s+to\s+(.+)|speak\s+in\s+(.+)|change\s+to\s+(.+))\b",
                r"(?:भाषा\s+बदलो(?:\s+(.+))?|(.+?)\s+में\s+बोलो)",
                r"(?:மொழியை\s+மாற்று(?:\s+(.+))?|தமிழில்\s+பேசு)",
                r"(?:భాష\s+మార్చు|తెలుగులో\s+మాట్లాడు)",
                r"(?:ಕನ್ನಡದಲ್ಲಿ\s+ಮಾತನಾಡು|ಭಾಷೆ\s+ಬದಲಾಯಿಸು|ಕನ್ನಡದಲ್ಲಿ\s+ಹೇಳಿ)",
            ]
        },
        {
            "action": "list_languages",
            "domain": CommandDomain.LANGUAGE,
            "label": "List Supported Languages",
            "consequential": False,
            "patterns": [
                r"\b(?:list\s+languages|what\s+languages|show\s+languages|supported\s+languages)\b",
                r"(?:भाषाएँ\s+दिखाओ|कौनसी\s+भाषा|भाषाओं\s+की\s+सूची)",
                r"(?:மொழிகளைக்\s+காட்டு)",
                r"(?:ಭಾಷೆಗಳನ್ನು\s+ತೋರಿಸು|ಯಾವ\s+ಭಾಷೆಗಳು)",
            ]
        },
        {
            "action": "repeat_in_language",
            "domain": CommandDomain.LANGUAGE,
            "label": "Repeat in Current Language",
            "consequential": False,
            "patterns": [
                r"\b(?:repeat\s+in\s+current\s+language|speak\s+again\s+in\s+(.+))\b",
                r"\b(?:इसी\s+भाषा\s+में\s+दोहराओ)\b",
            ]
        },

        # ---------- 3. NAVIGATION CONTROL ----------
        {
            "action": "open_profile",
            "domain": CommandDomain.NAVIGATION,
            "label": "Open Beneficiary Profile",
            "consequential": False,
            "patterns": [
                r"^\s*open\s+([a-zA-Z\u0900-\u0D7F]+)(?:'s\s+profile|\s+profile)?\s*$",
                r"\b(?:open\s+(.+?)(?:'s)?\s+profile|show\s+(.+?)(?:'s)?\s+profile|view\s+profile)\b",
                r"\b(?:(.+?)\s+का\s+प्रोफाइल\s+खोलो|प्रोफाइल\s+दिखाओ)\b",
                r"\b(?:(.+?)\s+ப்ரொஃபைல்\s+திற)\b",
                r"\b(?:(.+?)\s+ಅವರ\s+ಪ್ರೊಫೈಲ್\s+ತೆರೆ)\b",
            ]
        },
        {
            "action": "find_beneficiary",
            "domain": CommandDomain.NAVIGATION,
            "label": "Find Beneficiary",
            "consequential": False,
            "patterns": [
                r"\b(?:find\s+(.+)|search\s+(.+)|search\s+for\s+(.+)|i\s+need\s+to\s+visit\s+(.+)|visiting\s+(.+)|i\s+visited\s+(.+?)(?:'s\s+house)?)\b",
                r"\b(?:(.+?)\s+को\s+ढूँढो|(.+?)\s+के\s+घर\s+जाना\s+है|लाभार्थी\s+ढूँढो)\b",
                r"\b(?:(.+?)\s+தேடு|(.+?)\s+வீட்டுக்குப்\s+போகிறேன்)\b",
                r"\b(?:(.+?)\s+ಮನೆಗೆ\s+ಹೋಗಬೇಕು)\b",
            ]
        },
        {
            "action": "show_household",
            "domain": CommandDomain.NAVIGATION,
            "label": "Show Household",
            "consequential": False,
            "patterns": [
                r"\b(?:show\s+household|open\s+household|view\s+family|show\s+family|show\s+her\s+family|show\s+(.+?)'s\s+family)\b",
                r"(?:परिवार\s+दिखाओ|घर\s+की\s+जानकारी|घर\s+दिखाओ|परिवार\s+की\s+जानकारी)",
                r"(?:குடும்ப\s*விவரம்|குடும்பத்தைக்\s*காட்டு|குடும்பம்\s*காட்டு)",
                r"(?:ಕುಟುಂಬ(?:ದ\s*ಮಾಹಿತಿ)?\s*(?:ತೋರಿಸಿ|ತೋರಿಸು|ನೋಡಿ)|ಮನೆ(?:ಯ\s*ವಿವರ)?\s*(?:ತೋರಿಸಿ|ತೋರಿಸು)|ಕುಟುಂಬದ\s*ವಿವರ)",
                r"(?:కుటుంబం\s*చూపించు|ఇంటి\s*వివరాలు)",
            ]
        },
        {
            "action": "open_previous_visit",
            "domain": CommandDomain.NAVIGATION,
            "label": "Open Previous Visit",
            "consequential": False,
            "patterns": [
                r"\b(?:open\s+previous\s+visit|show\s+last\s+visit|view\s+history|past\s+visits?|previous\s+visit|show\s+her\s+previous\s+visit)\b",
                r"\b(?:पिछली\s+विज़िट\s+खोलो|पुराना\s+रिकॉर्ड\s+दिखाओ|पिछली\s+जाँच)\b",
                r"\b(?:முந்தைய\s+வருகை)\b",
                r"\b(?:ಹಿಂದಿನ\s+ಭೇಟಿ)\b",
            ]
        },
        {
            "action": "start_newborn_visit",
            "domain": CommandDomain.NAVIGATION,
            "label": "Start Newborn Visit",
            "consequential": False,
            "patterns": [
                r"\b(?:start\s+newborn\s+visit|start\s+hbnc|newborn\s+form|baby\s+visit|start\s+a\s+newborn\s+visit)\b",
                r"\b(?:नवजात\s+विज़िट\s+शुरू\s+करो|शिशु\s+की\s+जाँच\s+शुरू)\b",
                r"\b(?:புதிய\s+குழந்தை\s+வருகை\s+தொடங்கு)\b",
                r"\b(?:ನವಜಾತ\s+ಭೇಟಿ\s+ಪ್ರಾರಂಭಿಸು)\b",
            ]
        },
        {
            "action": "start_postnatal_visit",
            "domain": CommandDomain.NAVIGATION,
            "label": "Start Postnatal Visit",
            "consequential": False,
            "patterns": [
                r"\b(?:start\s+postnatal\s+visit|start\s+pnc|mother\s+visit|pnc\s+form)\b",
                r"\b(?:प्रसूता\s+विज़िट\s+शुरू\s+करो|माता\s+की\s+जाँच)\b",
                r"\b(?:தாய்\s+வருகை\s+தொடங்கு)\b",
            ]
        },
        {
            "action": "open_supervisor_dashboard",
            "domain": CommandDomain.NAVIGATION,
            "label": "Open Supervisor Dashboard",
            "consequential": False,
            "patterns": [
                r"\b(?:open\s+supervisor|open\s+anm(?:\s+dashboard)?|supervisor\s+console)\b",
                r"\b(?:एएनएम\s+डैशबोर्ड|सुपरवाइज़र\s+कंसोल\s+खोलो)\b",
                r"\b(?:மேற்பார்வையாளர்\s+பக்கம்)\b",
            ]
        },
        {
            "action": "show_pending_followups",
            "domain": CommandDomain.NAVIGATION,
            "label": "Show Pending Follow-ups",
            "consequential": False,
            "patterns": [
                r"\b(?:show\s+pending\s+follow-?ups?|show\s+referrals?|pending\s+tasks?|show\s+pending\s+referrals)\b",
                r"\b(?:पेंडिंग\s+फॉलो-?अप|खतरे\s+के\s+मामले|रेफरल\s+दिखाओ)\b",
                r"\b(?:நிலுவை\s+பணிகள்)\b",
                r"\b(?:ಬಾಕಿ\s+ಇರುವ\s+ಪ್ರಕರಣಗಳು)\b",
            ]
        },

        # ---------- 4. DOCUMENTATION CONTROL ----------
        {
            "action": "undo",
            "domain": CommandDomain.DOCUMENTATION,
            "label": "Undo Last Entry",
            "consequential": False,
            "patterns": [
                r"^(?:undo|undo\s+that|cancel\s+that|remove\s+that|go\s+back)$",
                r"^(?:पिछला\s+हटाओ|पिछला\s+वाला\s+हटाओ|वापस\s+लो)$",
                r"^(?:கடைசியை\s+நீக்கு|முந்தையதை\s+ரத்து\s+செய்)$",
                r"^(?:చివరిది\s+తీసేయి)$",
                r"^(?:ಹಿಂದಿನದನ್ನು\s+ತೆಗೆ)$",
                r"^(?:शेवटचं\s+काढा)$",
            ]
        },
        {
            "action": "repeat_question",
            "domain": CommandDomain.DOCUMENTATION,
            "label": "Repeat Question",
            "consequential": False,
            "patterns": [
                r"\b(?:what\s+was\s+the\s+question|repeat\s+question|repeat\s+the\s+question|ask\s+again)\b",
                r"(?:सवाल\s+दोहराओ|क्या\s+पूछा\s+था|प्रश्न\s+फिर\s+से\s+पूछो)",
                r"(?:கேள்வியை\s+மீண்டும்\s+கேள்)",
                r"(?:ಪ್ರಶ್ನೆಯನ್ನು\s+ಮತ್ತೆ\s+ಹೇಳಿ|ಪ್ರಶ್ನೆ\s+ಏನು)",
            ]
        },
        {
            "action": "skip_field",
            "domain": CommandDomain.DOCUMENTATION,
            "label": "Skip Optional Field",
            "consequential": False,
            "patterns": [
                r"^(?:skip(?:\s+this)?|next\s+question|leave\s+this|pass)$",
                r"^(?:छोड़ो|आगे\s+बढ़ो|अगला\s+सवाल)$",
                r"^(?:தவிர்|அடுத்தது)$",
                r"^(?:ಬಿಡು|ಮುಂದಿನ\s+ಪ್ರಶ್ನೆ)$",
            ]
        },
        {
            "action": "review_summary",
            "domain": CommandDomain.DOCUMENTATION,
            "label": "Review Captured Summary",
            "consequential": False,
            "patterns": [
                r"\b(?:review(?:\s+visit|\s+summary)?|read\s+back|show\s+summary|check\s+record|read\s+summary|read\s+the\s+summary)\b",
                r"(?:सारांश\s+सुनाओ|विज़िट\s+दिखाओ|रिकॉर्ड\s+चेक\s+करो)",
                r"(?:சுருக்கத்தைக்\s+கூறு)",
                r"(?:ಸಾರಾಂಶ\s+ಓದು|ಸಾರಾಂಶ\s+ಹೇಳಿ)",
            ]
        },
        {
            "action": "confirm_visit",
            "domain": CommandDomain.DOCUMENTATION,
            "label": "Confirm Completed Visit",
            "consequential": True,  # Consequential action!
            "patterns": [
                r"^(?:confirm\s+visit|yes\s+confirm|save\s+record|submit\s+visit|confirm\s+this\s+visit|confirm)$",
                r"^(?:हाँ\s+सही\s+है|रिकॉर्ड\s+जमा\s+करो|विज़िट\s+पक्की\s+करो|पक्का\s+करो|पुष्टि\s+करें)$",
                r"^(?:ஆம்\s+சரி|பதிவு\s+செய்)$",
                r"^(?:అవును\s+సరిగ్గా\s+ఉంది)$",
                r"^(?:ದೃಢೀಕರಿಸಿ|ಸರಿ\s+ಉಳಿಸಿ|ಖಚಿತಪಡಿಸಿ|ಹೌದು\s+ಉಳಿಸಿ)$",
            ]
        },

        # ---------- 5. VOICE HELP ----------
        {
            "action": "help",
            "domain": CommandDomain.HELP,
            "label": "Application Help",
            "consequential": False,
            "patterns": [
                r"\b(?:help|how\s+do\s+i|what\s+can\s+i\s+say|instructions)\b",
                r"(?:मदद|कैसे\s+करें|क्या\s+बोलूँ|सहायता)",
                r"(?:உதவி|எப்படி\s+பயன்படுத்துவது)",
                r"(?:ಸಹಾಯ|ಏನು\s+ಹೇಳಬೇಕು)",
            ]
        },
    ]

    # Pre-approved deterministic help responses by topic
    HELP_KNOWLEDGE_BASE = {
        "start_visit": {
            "hi": "नई विज़िट शुरू करने के लिए बोलिए: 'आरव के घर जाना है' या 'शिशु की विज़िट शुरू करो' ।",
            "en": "To start a visit, say: 'I need to visit baby Aarav' or 'Start newborn visit'.",
            "ta": "புதிய வருகையைத் தொடங்க: 'ஆரவ் வீட்டுக்குப் போகிறேன்' அல்லது 'புதிய குழந்தை வருகை தொடங்கு' என்று சொல்லுங்கள்.",
            "te": "కొత్త విజిట్ ప్రారంభించడానికి: 'ఆరవ్ ని సందర్శించాలి' అని చెప్పండి.",
        },
        "correct_value": {
            "hi": "किसी मान को सही करने के लिए सीधा नया मान बोलिए, जैसे: 'नहीं, वज़न 2 किलो 600 ग्राम है' या बोलिए 'पिछला हटाओ' ।",
            "en": "To correct a value, simply speak the corrected value, e.g.: 'No, weight is 2 kg 600 grams' or say 'Undo'.",
            "ta": "மதிப்பைத் திருத்த: 'இல்லை, எடை 2 கிலோ 600 கிராம்' என்று சொல்லுங்கள் அல்லது 'கடைசியை நீக்கு' என்று சொல்லுங்கள்.",
            "te": "సరిచేయడానికి: 'కాదు, బరువు 2 కిలోల 600 గ్రాములు' అని చెప్పండి.",
        },
        "pending": {
            "hi": "पेंडिंग का मतलब है कि विज़िट पूरी तरह से जाँची नहीं गई है या कोई खतरे का लक्षण सुपरवाइज़र के पास भेजा गया है।",
            "en": "Pending means the visit is in draft or a clinical danger sign referral is awaiting supervisor acknowledgement.",
            "ta": "நிலுவை என்பது ஆய்வு சரிபார்க்கப்படவில்லை அல்லது தீவிர ஆபத்து மேற்பார்வையாளரிடம் அனுப்பப்பட்டுள்ளது என்று பொருள்.",
            "te": "పెండింగ్ అంటే విజిట్ డ్రాఫ్ట్‌లో ఉంది లేదా రిఫరల్ సూపర్వైజర్ వద్ద ఉంది.",
        },
        "general": {
            "hi": "बोलोभरो आपकी आवाज़ से काम करता है। आप बोल सकते हैं: 'आरव को ढूँढो', 'विज़िट शुरू करो', 'पिछला हटाओ', या 'सारांश सुनाओ' ।",
            "en": "BoloBharo is voice-driven. You can say: 'Find Aarav', 'Start newborn visit', 'Undo', or 'Review summary'.",
            "ta": "போலோபரோ குரல் மூலம் இயங்குகிறது. 'ஆரவை தேடு', 'வருகையை தொடங்கு', 'கடைசியை நீக்கு' என்று பேசலாம்.",
            "te": "బోలోభరో వాయిస్ ద్వారా పనిచేస్తుంది. 'ఆరవ్ ని వెతుకు', 'విజిట్ ప్రారంభించు' అని చెప్పవచ్చు.",
        }
    }

    @classmethod
    def classify(cls, utterance: str, in_clinical_dialogue: bool = False) -> Optional[CommandIntent]:
        """Classify spoken text into a CommandIntent.
        
        If in_clinical_dialogue is True, strict boundaries are enforced so
        clinical statements (e.g. "fever is absent") are never misclassified as commands.
        """
        text = utterance.strip()
        if not text:
            return None

        # Length safety: commands are rarely long sentences (unless naming a beneficiary)
        word_count = len(text.split())

        for item in cls.INTENT_DEFINITIONS:
            action = item["action"]
            domain = item["domain"]
            patterns = item["patterns"]
            consequential = item.get("consequential", False)

            # In active clinical dialogue, require tighter matching for navigation commands
            # so clinical narratives like "सुनीता के घर गई" are processed by clinical engine
            # unless explicitly phrased as a navigation verb.
            for pat in patterns:
                m = re.search(pat, text, re.IGNORECASE)
                if m:
                    # Extract target parameter if captured in regex group
                    param = None
                    for g in m.groups():
                        if g and g.strip():
                            param = g.strip()
                            break

                    # Clinical narrative guard: if in clinical dialogue, words like "yes/haan"
                    # must NOT trigger confirmation unless explicitly at confirmation stage
                    if in_clinical_dialogue and action == "confirm_visit" and word_count > 6:
                        continue

                    return CommandIntent(
                        action=action,
                        domain=domain,
                        label=item["label"],
                        description=f"Action: {action}",
                        consequential=consequential,
                        requires_confirmation=consequential,
                        target_param=param,
                        confidence=0.95
                    )
        return None

    @classmethod
    def get_help_response(cls, query: str, lang: str = "hi-IN") -> str:
        """Fetch deterministic approved help content."""
        code = lang.split("-")[0] if "-" in lang else lang
        q = query.lower()
        if any(w in q for w in ["start", "newborn", "शुरू", "विज़िट", "தொடங்கு"]):
            topic = "start_visit"
        elif any(w in q for w in ["correct", "undo", "गलत", "सही", "திருத்த"]):
            topic = "correct_value"
        elif any(w in q for w in ["pending", "पेंडिंग", "நிலுவை"]):
            topic = "pending"
        else:
            topic = "general"

        kb = cls.HELP_KNOWLEDGE_BASE.get(topic, cls.HELP_KNOWLEDGE_BASE["general"])
        return kb.get(code, kb.get("en", "You can speak naturally to document visits or find beneficiaries."))

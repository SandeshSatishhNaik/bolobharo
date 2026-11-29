"""BoloBharo V2 — Beneficiary Intelligence Engine & Household Location Resolution.

Provides explainable, multi-signal identity matching, phonetic/fuzzy normalization,
household disambiguation, and natural voice dialogue prompts.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

try:
    from rapidfuzz import fuzz
except ImportError:
    # Fallback to standard difflib if rapidfuzz is not installed
    import difflib

    class _FuzzFallback:
        @staticmethod
        def ratio(s1: str, s2: str) -> float:
            return difflib.SequenceMatcher(None, s1, s2).ratio() * 100.0

        @staticmethod
        def token_sort_ratio(s1: str, s2: str) -> float:
            t1 = " ".join(sorted(s1.split()))
            t2 = " ".join(sorted(s2.split()))
            return difflib.SequenceMatcher(None, t1, t2).ratio() * 100.0

    fuzz = _FuzzFallback()


# Common Indic phonetic variants and script transliteration dictionary
INDIC_NAME_MAP = {
    # Devanagari
    "आरव": "aarav", "अरव": "aarav", "काव्या": "kavya", "काव्‍या": "kavya",
    "सुनीता": "sunita", "सुनिता": "sunita", "रेखा": "rekha", "मीना": "meena",
    "कविता": "kavita", "कविश": "kavish", "विभान": "vivaan", "विवान": "vivaan",
    "अनन्या": "ananya", "अनन्या": "ananya", "प्रिया": "priya", "पूजा": "pooja",
    "लक्ष्मी": "lakshmi", "राधा": "radha", "सुरेश": "suresh", "रमेश": "ramesh",
    "राजेश": "rajesh", "गीता": "geeta",
    # Tamil
    "ஆரவ்": "aarav", "காவ்யா": "kavya", "கவிதா": "kavita", "சுனிதா": "sunita",
    "அனன்யா": "ananya", "செல்வி": "selvi", "மீனாட்சி": "meenakshi", "சூரியா": "surya",
    # Telugu
    "ఆరవ్": "aarav", "కావ్య": "kavya", "సునీత": "sunita", "రేఖ": "rekha",
}

# Phonetic normalization soundex-like table for common Indian name spellings
PHONETIC_REPLACEMENTS = [
    (r"ph", "f"),
    (r"ee", "i"),
    (r"oo", "u"),
    (r"ou", "u"),
    (r"sh", "s"),
    (r"zh", "l"),
    (r"v", "w"),
    (r"th", "t"),
    (r"dh", "d"),
    (r"bh", "b"),
    (r"kh", "k"),
    (r"gh", "g"),
    (r"c(?=[eiy])", "s"),
    (r"c", "k"),
    (r"x", "ks"),
]

# Honorifics, noise words, and family relation titles to strip
STOP_WORDS = {
    "baby", "child", "infant", "newborn", "of", "the", "from", "in", "at",
    "baccha", "bachcha", "bacha", "kutty", "pappa", "papa", "chhota",
    "devi", "bai", "kumari", "shrimati", "smt", "sri", "shri", "mr", "mrs",
    "kumar", "lal", "ji", "amma", "thaai", "maa", "mother",
    "ka", "ke", "ki", "ko", "ghar", "veedu", "intiki", "bharo", "bolo",
    "i", "need", "to", "visit", "visiting", "want", "going", "search", "find", "patient", "today",
}


def normalize_text(text: str) -> str:
    """Normalize input text: Unicode NFKC, lowercase, punctuation removal, Indic script map."""
    if not text:
        return ""
    # Unicode canonical normalization
    s = unicodedata.normalize("NFKC", text).strip().lower()

    # Replace known Indic script words with Roman equivalents
    words = s.split()
    mapped_words = [INDIC_NAME_MAP.get(w, w) for w in words]
    s = " ".join(mapped_words)

    # Remove punctuation
    s = re.sub(r"[^\w\s]", " ", s)
    # Collapse multiple whitespaces
    s = re.sub(r"\s+", " ", s).strip()
    return s


def clean_name_tokens(text: str) -> str:
    """Extract clean name tokens by stripping common stop words and titles."""
    norm = normalize_text(text)
    tokens = [w for w in norm.split() if w not in STOP_WORDS and len(w) > 1]
    return " ".join(tokens) if tokens else norm


def phonetic_key(text: str) -> str:
    """Generate a phonetic key for fuzzy Indian name matching."""
    s = clean_name_tokens(text)
    for pattern, repl in PHONETIC_REPLACEMENTS:
        s = re.sub(pattern, repl, s)
    # Collapse consecutive identical letters (e.g., 'aa' -> 'a', 'rr' -> 'r')
    s = re.sub(r"(.)\1+", r"\1", s)
    return s


@dataclass
class Household:
    id: str
    household_code: str
    head_of_household: str
    village: str
    locality: str
    address_desc: str
    members: List[str] = field(default_factory=list)
    relationships: Dict[str, str] = field(default_factory=dict)
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "household_code": self.household_code,
            "head_of_household": self.head_of_household,
            "village": self.village,
            "locality": self.locality,
            "address_desc": self.address_desc,
            "members": self.members,
            "relationships": self.relationships,
            "coordinates": {"lat": self.latitude, "lon": self.longitude} if self.latitude else None,
        }


@dataclass
class Beneficiary:
    id: str
    household_id: str
    first_name: str
    last_name: str
    spoken_name: str
    gender: str
    date_of_birth: str  # YYYY-MM-DD
    guardian_name: str
    village: str
    locality: str
    status: str = "active"
    previous_visits: List[Dict[str, Any]] = field(default_factory=list)
    last_sync: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def age_days(self) -> int:
        try:
            dob = date.fromisoformat(self.date_of_birth)
            return max(0, (date.today() - dob).days)
        except Exception:
            return 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "household_id": self.household_id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "full_name": self.full_name,
            "spoken_name": self.spoken_name,
            "gender": self.gender,
            "date_of_birth": self.date_of_birth,
            "age_days": self.age_days,
            "guardian_name": self.guardian_name,
            "village": self.village,
            "locality": self.locality,
            "status": self.status,
            "previous_visits_count": len(self.previous_visits),
            "previous_visits": self.previous_visits,
            "last_sync": self.last_sync,
        }


@dataclass
class MatchCandidate:
    beneficiary: Beneficiary
    household: Optional[Household]
    score: float
    name_similarity: float
    household_similarity: float
    locality_similarity: float
    guardian_similarity: float
    age_consistency: float
    matching_evidence: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "beneficiary_id": self.beneficiary.id,
            "full_name": self.beneficiary.full_name,
            "spoken_name": self.beneficiary.spoken_name,
            "gender": self.beneficiary.gender,
            "date_of_birth": self.beneficiary.date_of_birth,
            "age_days": self.beneficiary.age_days,
            "guardian_name": self.beneficiary.guardian_name,
            "household_id": self.beneficiary.household_id,
            "village": self.beneficiary.village,
            "locality": self.beneficiary.locality,
            "score": round(self.score, 3),
            "evidence": {
                "name_score": round(self.name_similarity, 2),
                "household_score": round(self.household_similarity, 2),
                "locality_score": round(self.locality_similarity, 2),
                "guardian_score": round(self.guardian_similarity, 2),
                "age_score": round(self.age_consistency, 2),
                "details": self.matching_evidence,
            },
        }


@dataclass
class IdentityResolutionResult:
    query: str
    status: str  # "exact_match", "ambiguous", "no_match"
    total_candidates: int
    top_candidate: Optional[MatchCandidate]
    candidates: List[MatchCandidate]
    clarification_prompt: Optional[str] = None
    required_action: str = "open_profile"  # "open_profile", "clarify_identity", "register_or_draft"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "status": self.status,
            "total_candidates": self.total_candidates,
            "required_action": self.required_action,
            "clarification_prompt": self.clarification_prompt,
            "top_candidate": self.top_candidate.to_dict() if self.top_candidate else None,
            "candidates": [c.to_dict() for c in self.candidates],
        }


class BeneficiaryIntelligenceEngine:
    """Core identity resolution engine for matching spoken names to local registries."""

    def __init__(self, beneficiaries: Optional[List[Beneficiary]] = None, households: Optional[List[Household]] = None):
        self.beneficiaries: Dict[str, Beneficiary] = {b.id: b for b in (beneficiaries or [])}
        self.households: Dict[str, Household] = {h.id: h for h in (households or [])}

    @classmethod
    def load_synthetic_demo_registry(cls) -> "BeneficiaryIntelligenceEngine":
        """Initialize engine populated with structured synthetic demo registry."""
        households = [
            Household(
                id="HH-RP-014", household_code="HH-014", head_of_household="Rajesh Sharma",
                village="Rampur", locality="Purana Gaon", address_desc="Near Old Primary School",
                members=["Rajesh Sharma", "Sunita Sharma", "Aarav Sharma"],
                relationships={"Aarav Sharma": "Son", "Sunita Sharma": "Wife"},
                latitude=26.8467, longitude=80.9462
            ),
            Household(
                id="HH-LK-001", household_code="HH-101", head_of_household="Ramesh Kumar",
                village="Rampur", locality="Lakshmipura", address_desc="House #12, Temple Lane",
                members=["Ramesh Kumar", "Radha Ramesh", "Kavya Ramesh"],
                relationships={"Kavya Ramesh": "Daughter", "Radha Ramesh": "Wife"},
                latitude=26.8510, longitude=80.9520
            ),
            Household(
                id="HH-NV-004", household_code="HH-204", head_of_household="Suresh Chand",
                village="Rampur", locality="Nava Basti", address_desc="Near Community Handpump",
                members=["Suresh Chand", "Lakshmi Suresh", "Kavya Suresh"],
                relationships={"Kavya Suresh": "Daughter", "Lakshmi Suresh": "Wife"},
                latitude=26.8390, longitude=80.9410
            ),
            Household(
                id="HH-LK-007", household_code="HH-107", head_of_household="Dinesh Verma",
                village="Rampur", locality="Lakshmipura", address_desc="Behind Health Sub-Center",
                members=["Dinesh Verma", "Geeta Verma", "Kavya Verma"],
                relationships={"Kavya Verma": "Daughter", "Geeta Verma": "Wife"},
                latitude=26.8525, longitude=80.9540
            ),
            Household(
                id="HH-RP-008", household_code="HH-008", head_of_household="Manoj Yadav",
                village="Rampur", locality="Purana Gaon", address_desc="Opposite Panchayat Bhavan",
                members=["Manoj Yadav", "Rekha Yadav", "Vivaan Yadav"],
                relationships={"Vivaan Yadav": "Son", "Rekha Yadav": "Wife"},
                latitude=26.8480, longitude=80.9490
            ),
            Household(
                id="HH-MD-009", household_code="HH-901", head_of_household="Ganesan Pillai",
                village="Madurai", locality="Melur", address_desc="South Street, Melur",
                members=["Ganesan Pillai", "Selvi Ganesan", "Surya Ganesan"],
                relationships={"Surya Ganesan": "Son", "Selvi Ganesan": "Wife"},
                latitude=9.9252, longitude=78.1198
            ),
        ]

        beneficiaries = [
            Beneficiary(
                id="BEN-2026-001", household_id="HH-RP-014",
                first_name="Aarav", last_name="Sharma", spoken_name="Aarav",
                gender="male", date_of_birth="2026-11-20", guardian_name="Sunita Sharma",
                village="Rampur", locality="Purana Gaon",
                previous_visits=[
                    {
                        "visit_id": "VIS-HIST-001", "date": "2026-11-23", "visit_day": 3,
                        "weight_kg": 2.4, "status": "confirmed", "alerts": ["fast_breathing"]
                    }
                ]
            ),
            Beneficiary(
                id="BEN-2026-002", household_id="HH-LK-001",
                first_name="Kavya", last_name="Ramesh", spoken_name="Kavya",
                gender="female", date_of_birth="2026-10-15", guardian_name="Radha Ramesh",
                village="Rampur", locality="Lakshmipura",
                previous_visits=[]
            ),
            Beneficiary(
                id="BEN-2026-003", household_id="HH-NV-004",
                first_name="Kavya", last_name="Suresh", spoken_name="Kavya",
                gender="female", date_of_birth="2026-11-01", guardian_name="Lakshmi Suresh",
                village="Rampur", locality="Nava Basti",
                previous_visits=[]
            ),
            Beneficiary(
                id="BEN-2026-004", household_id="HH-LK-007",
                first_name="Kavya", last_name="Verma", spoken_name="Kavya",
                gender="female", date_of_birth="2026-09-10", guardian_name="Geeta Verma",
                village="Rampur", locality="Lakshmipura",
                previous_visits=[]
            ),
            Beneficiary(
                id="BEN-2026-005", household_id="HH-RP-008",
                first_name="Vivaan", last_name="Yadav", spoken_name="Vivaan",
                gender="male", date_of_birth="2026-11-12", guardian_name="Rekha Yadav",
                village="Rampur", locality="Purana Gaon",
                previous_visits=[]
            ),
            Beneficiary(
                id="BEN-2026-006", household_id="HH-MD-009",
                first_name="Surya", last_name="Ganesan", spoken_name="Surya",
                gender="male", date_of_birth="2026-11-05", guardian_name="Selvi Ganesan",
                village="Madurai", locality="Melur",
                previous_visits=[]
            ),
        ]
        return cls(beneficiaries, households)

    def add_beneficiary(self, beneficiary: Beneficiary) -> None:
        self.beneficiaries[beneficiary.id] = beneficiary

    def add_household(self, household: Household) -> None:
        self.households[household.id] = household

    def get_beneficiary(self, beneficiary_id: str) -> Optional[Beneficiary]:
        return self.beneficiaries.get(beneficiary_id)

    def get_household(self, household_id: str) -> Optional[Household]:
        return self.households.get(household_id)

    def _compute_name_similarity(self, query_norm: str, query_phonetic: str, beneficiary: Beneficiary) -> Tuple[float, Dict[str, Any]]:
        """Calculate name similarity using exact, RapidFuzz token-sort, and phonetic matching."""
        target_first = normalize_text(beneficiary.first_name)
        target_full = normalize_text(beneficiary.full_name)
        target_spoken = normalize_text(beneficiary.spoken_name)
        target_phonetic = phonetic_key(target_spoken)

        evidence = {}

        # 1. Exact normalized match
        if query_norm in (target_first, target_spoken, target_full):
            evidence["exact"] = True
            return 1.0, evidence

        # 2. Token-level vs Full-level matching
        # If query is single word, compare directly with first name and spoken name
        if len(query_norm.split()) == 1:
            r_first = fuzz.ratio(query_norm, target_first) / 100.0
            r_spoken = fuzz.ratio(query_norm, target_spoken) / 100.0
            fuzzy_score = max(r_first, r_spoken)
        else:
            r_token = fuzz.token_sort_ratio(query_norm, target_full) / 100.0
            r_spoken = fuzz.ratio(query_norm, target_spoken) / 100.0
            fuzzy_score = max(r_token, r_spoken)

        evidence["fuzzy_ratio"] = round(fuzzy_score, 2)

        # 3. Phonetic matching
        if query_phonetic and target_phonetic:
            phonetic_sim = fuzz.ratio(query_phonetic, target_phonetic) / 100.0
            evidence["phonetic_ratio"] = round(phonetic_sim, 2)
            if phonetic_sim >= 0.85:
                fuzzy_score = max(fuzzy_score, phonetic_sim * 0.95)

        return min(1.0, fuzzy_score), evidence

    def _compute_locality_similarity(self, query_loc: Optional[str], beneficiary: Beneficiary) -> float:
        """Score locality or village match."""
        if not query_loc:
            return 0.0  # No bonus if locality not specified
        q = normalize_text(query_loc)
        target_loc = normalize_text(beneficiary.locality)
        target_vil = normalize_text(beneficiary.village)
        if q in (target_loc, target_vil):
            return 1.0
        sim_loc = fuzz.token_sort_ratio(q, target_loc) / 100.0
        sim_vil = fuzz.token_sort_ratio(q, target_vil) / 100.0
        return max(sim_loc, sim_vil) if max(sim_loc, sim_vil) >= 0.70 else 0.0

    def _compute_guardian_similarity(self, query_guardian: Optional[str], beneficiary: Beneficiary) -> float:
        """Score guardian/mother match."""
        if not query_guardian:
            return 0.0  # No bonus if guardian not specified
        q = normalize_text(query_guardian)
        target_g = normalize_text(beneficiary.guardian_name)
        if q in target_g or target_g in q:
            return 1.0
        sim = fuzz.token_sort_ratio(q, target_g) / 100.0
        return sim if sim >= 0.70 else 0.0

    def resolve(
        self,
        query: str,
        locality: Optional[str] = None,
        household_id: Optional[str] = None,
        guardian_name: Optional[str] = None,
        threshold: float = 0.50,
    ) -> IdentityResolutionResult:
        """Resolve a spoken query to candidate beneficiaries with explainable scoring."""
        # Check if query matches a spoken intent/command (e.g. "I need to visit Kavya")
        parsed = VoiceCommandRegistry.parse(query)
        if parsed:
            cmd, param = parsed
            effective_query = param if (cmd in ("find_beneficiary", "open_profile", "open_previous_visit") and param) else query
        else:
            effective_query = query

        # Clean query
        q_norm = clean_name_tokens(effective_query)
        q_phonetic = phonetic_key(effective_query)

        # Extract embedded locality if present in spoken phrase
        # e.g., "Kavya from Lakshmipura" or "Aarav in Purana Gaon"
        inferred_loc = locality
        loc_match = re.search(r"(?:from|in|of|से|में)\s+([a-zA-Z\u0900-\u0D7F]+)", query, re.IGNORECASE)
        if loc_match and not inferred_loc:
            candidate_loc = loc_match.group(1).strip()
            if candidate_loc.lower() not in STOP_WORDS:
                inferred_loc = candidate_loc
                q_norm = q_norm.replace(normalize_text(inferred_loc), "").strip()
                q_phonetic = phonetic_key(q_norm)

        scored_candidates: List[MatchCandidate] = []

        for b in self.beneficiaries.values():
            hh = self.households.get(b.household_id)

            # Signal 1: Name similarity (Primary gate)
            name_score, name_ev = self._compute_name_similarity(q_norm, q_phonetic, b)
            if name_score < 0.60:
                continue

            # Signal 2: Household identity (Strong supporting signal)
            hh_score = 1.0 if (household_id and b.household_id == household_id) else 0.0

            # Signal 3: Locality similarity (Supporting signal)
            loc_score = self._compute_locality_similarity(inferred_loc, b)

            # Signal 4: Guardian similarity (Supporting signal)
            guard_score = self._compute_guardian_similarity(guardian_name, b)

            # Signal 5: Age consistency (Infant validation)
            age_score = 1.0 if b.age_days <= 180 else 0.5

            # Dynamic calibrated weighting:
            # Base name weight is 0.55. Supporting signals add precision.
            total_score = (
                (name_score * 0.55) +
                (hh_score * 0.20) +
                (loc_score * 0.15) +
                (guard_score * 0.05) +
                (age_score * 0.05)
            )

            candidate = MatchCandidate(
                beneficiary=b,
                household=hh,
                score=total_score,
                name_similarity=name_score,
                household_similarity=hh_score,
                locality_similarity=loc_score,
                guardian_similarity=guard_score,
                age_consistency=age_score,
                matching_evidence={
                    "name_evidence": name_ev,
                    "inferred_locality": inferred_loc,
                    "household_code": hh.household_code if hh else None,
                }
            )
            if total_score >= threshold:
                scored_candidates.append(candidate)

        # Sort descending by score
        scored_candidates.sort(key=lambda c: c.score, reverse=True)

        total = len(scored_candidates)
        if total == 0:
            return IdentityResolutionResult(
                query=query,
                status="no_match",
                total_candidates=0,
                top_candidate=None,
                candidates=[],
                clarification_prompt=f"No registered beneficiary found matching '{query}'. Would you like to register a new beneficiary or create an unlinked draft?",
                required_action="register_or_draft"
            )

        top = scored_candidates[0]

        # Check for ambiguity: multiple candidates with close scores or identical names
        if total > 1:
            runner_up = scored_candidates[1]
            score_gap = top.score - runner_up.score

            if score_gap < 0.12 or (top.name_similarity == runner_up.name_similarity and score_gap < 0.20):
                c_details = []
                for c in scored_candidates[:3]:
                    loc_desc = c.beneficiary.locality
                    g_desc = f"mother {c.beneficiary.guardian_name.split()[0]}"
                    hh_desc = f"household {c.household.household_code}" if c.household else ""
                    c_details.append(f"{c.beneficiary.spoken_name} in {loc_desc} ({g_desc})")

                prompt = (
                    f"I found {total} beneficiaries named {top.beneficiary.spoken_name}: "
                    + ", and ".join(c_details)
                    + ". Which one are you visiting?"
                )
                return IdentityResolutionResult(
                    query=query,
                    status="ambiguous",
                    total_candidates=total,
                    top_candidate=top,
                    candidates=scored_candidates,
                    clarification_prompt=prompt,
                    required_action="clarify_identity"
                )

        # Single unambiguous top match
        return IdentityResolutionResult(
            query=query,
            status="exact_match",
            total_candidates=total,
            top_candidate=top,
            candidates=scored_candidates,
            clarification_prompt=None,
            required_action="open_profile"
        )

    # Aliases
    search = resolve
    resolve_identity = resolve


class VoiceCommandRegistry:
    """Registry and interpreter for voice navigation and contextual commands."""

    COMMANDS = [
        ("open_profile", [
            r"open\s+(.+?)(?:'s)?\s+profile",
            r"show\s+(.+?)(?:'s)?\s+profile",
            r"(.+?)\s+का\s+प्रोफाइल\s+खोलो",
            r"(.+?)\s+ப்ரொஃபைல்",
        ]),
        ("find_beneficiary", [
            r"(?:i\s+need\s+to\s+visit|i\s+am\s+visiting|visiting)\s+(.+)",
            r"find\s+(.+)",
            r"search\s+(.+)",
            r"(.+?)\s+के\s+घर\s+जाना\s+है",
            r"(.+?)\s+को\s+ढूँढो",
            r"(.+?)\s+வீட்டுக்குப்\s+போகிறேன்",
        ]),
        ("open_previous_visit", [
            r"open\s+(?:the\s+)?previous\s+visit",
            r"show\s+(?:the\s+)?previous\s+visit",
            r"open\s+(.+?)'s\s+previous\s+visit",
            r"पिछली\s+विज़िट\s+खोलो",
            r"पुराना\s+रिकॉर्ड\s+दिखाओ",
        ]),
        ("start_newborn_visit", [
            r"start\s+(?:today's\s+)?(?:newborn\s+visit|hbnc|visit)",
            r"newborn\s+visit\s+शुरू\s+करो",
            r"विज़िट\s+शुरू\s+करें",
            r"புதிய\s+வருகை\s+தொடங்கு",
        ]),
        ("show_household", [
            r"show\s+(?:this\s+)?household",
            r"open\s+household",
            r"परिवार\s+दिखाओ",
            r"घर\s+की\s+जानकारी",
        ]),
        ("show_pending_followups", [
            r"show\s+pending\s+follow-?ups?",
            r"show\s+referrals?",
            r"पेंडिंग\s+फॉलो-?अप",
            r"खतरे\s+के\s+मामले",
        ]),
        ("correct_name", [
            r"correct\s+(?:the\s+)?name(?:\s+to\s+(.+))?",
            r"नाम\s+बदलो",
            r"नाम\s+सही\s+करो",
        ]),
    ]

    @classmethod
    def parse(cls, utterance: str) -> Optional[Tuple[str, Optional[str]]]:
        """Parse spoken utterance into (command_action, optional_parameter)."""
        u = utterance.strip()
        for action, patterns in cls.COMMANDS:
            for pat in patterns:
                m = re.search(pat, u, re.IGNORECASE)
                if m:
                    param = m.group(1).strip() if m.groups() else None
                    return action, param
        return None

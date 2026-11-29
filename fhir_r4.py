"""BoloBharo V2 — HL7 FHIR R4 ASHA Server & ABDM Compliant Health Data Engine.

Implements HL7 FHIR R4 (Fast Healthcare Interoperability Resources, Release 4)
aligned with Ayushman Bharat Digital Mission (ABDM) Indian EHR Standards:
- Patient (Demographics, Mother Contact, Locality)
- Encounter (Home Health HBNC Visits by ASHA)
- Observation (LOINC 29463-7 Weight, LOINC 9279-1 Respiratory Rate, LOINC 8310-5 Temperature, LOINC 63895-7 Feeding)
- ServiceRequest (Urgent HBNC Danger Sign Referrals to CHC/ANM)
- CapabilityStatement (FHIR Conformance Metadata)
- Bundle (Document & Collection Bundles for HIE Interoperability)
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional


FHIR_VERSION = "4.0.1"
ABDM_SYSTEM = "https://abdm.gov.in"
BOLOBHARO_SYSTEM = "https://bolobharo.gov.in"
LOINC_SYSTEM = "http://loinc.org"
SNOMED_SYSTEM = "http://snomed.info/sct"
UCUM_SYSTEM = "http://unitsofmeasure.org"


def get_capability_statement() -> Dict[str, Any]:
    """Official HL7 FHIR R4 CapabilityStatement for BoloBharo ASHA Server."""
    return {
        "resourceType": "CapabilityStatement",
        "id": "bolobharo-asha-fhir-server",
        "status": "active",
        "date": datetime.now().isoformat(),
        "publisher": "BoloBharo Healthcare Systems / Wispr Flow",
        "kind": "instance",
        "software": {
            "name": "BoloBharo V2 FHIR R4 Server",
            "version": "2.0.0",
            "releaseDate": "2026-11-29"
        },
        "implementation": {
            "description": "ASHA Community Health FHIR R4 Engine for Maternal & Newborn Health (HBNC/HBYC/ANC)",
            "url": "http://localhost:8000/api/v1/fhir"
        },
        "fhirVersion": FHIR_VERSION,
        "format": ["application/json", "application/fhir+json"],
        "rest": [
            {
                "mode": "server",
                "security": {
                    "cors": True,
                    "service": [
                        {
                            "coding": [
                                {
                                    "system": "http://terminology.hl7.org/CodeSystem/restful-security-service",
                                    "code": "SMART-on-FHIR"
                                }
                            ]
                        }
                    ]
                },
                "resource": [
                    {
                        "type": "Patient",
                        "profile": "https://nrces.in/ndhm/fhir/r4/StructureDefinition/Patient",
                        "interaction": [{"code": "read"}, {"code": "search-type"}, {"code": "create"}]
                    },
                    {
                        "type": "Encounter",
                        "profile": "https://nrces.in/ndhm/fhir/r4/StructureDefinition/Encounter",
                        "interaction": [{"code": "read"}, {"code": "search-type"}, {"code": "create"}]
                    },
                    {
                        "type": "Observation",
                        "profile": "https://nrces.in/ndhm/fhir/r4/StructureDefinition/Observation",
                        "interaction": [{"code": "read"}, {"code": "search-type"}]
                    },
                    {
                        "type": "ServiceRequest",
                        "profile": "https://nrces.in/ndhm/fhir/r4/StructureDefinition/ServiceRequest",
                        "interaction": [{"code": "read"}, {"code": "search-type"}, {"code": "update"}]
                    },
                    {
                        "type": "Bundle",
                        "interaction": [{"code": "read"}, {"code": "create"}]
                    }
                ]
            }
        ]
    }


def to_fhir_patient(ben: Dict[str, Any], hh: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Serialize Beneficiary to FHIR R4 Patient."""
    ben_id = ben.get("id") or str(uuid.uuid4())
    gender_map = {
        "male": "male",
        "boy": "male",
        "m": "male",
        "female": "female",
        "girl": "female",
        "f": "female"
    }
    raw_gender = str(ben.get("gender") or "unknown").lower()
    fhir_gender = gender_map.get(raw_gender, "unknown")

    locality = ben.get("locality") or (hh.get("locality") if hh else "Main Locality")
    village = ben.get("village") or (hh.get("village") if hh else "Rampur")

    return {
        "resourceType": "Patient",
        "id": ben_id,
        "meta": {
            "versionId": "1",
            "lastUpdated": datetime.now().isoformat(),
            "profile": ["https://nrces.in/ndhm/fhir/r4/StructureDefinition/Patient"]
        },
        "identifier": [
            {
                "use": "official",
                "system": f"{ABDM_SYSTEM}/abha",
                "value": f"91-{ben_id.replace('-', '')[:14]}"
            },
            {
                "use": "secondary",
                "system": f"{BOLOBHARO_SYSTEM}/beneficiary",
                "value": ben_id
            }
        ],
        "active": True,
        "name": [
            {
                "use": "official",
                "text": ben.get("spoken_name") or "Child",
                "family": ben.get("last_name") or "",
                "given": [ben.get("first_name") or ben.get("spoken_name") or "Child"]
            }
        ],
        "gender": fhir_gender,
        "birthDate": ben.get("date_of_birth") or "2026-11-01",
        "address": [
            {
                "use": "home",
                "type": "physical",
                "line": [locality],
                "city": village,
                "district": "Mysuru",
                "state": "Karnataka",
                "postalCode": "570001",
                "country": "IND"
            }
        ],
        "contact": [
            {
                "relationship": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v2-0131",
                                "code": "MTH",
                                "display": "Mother"
                            }
                        ]
                    }
                ],
                "name": {
                    "use": "usual",
                    "text": ben.get("guardian_name") or "Mother / Guardian"
                }
            }
        ]
    }


def to_fhir_encounter(visit: Dict[str, Any], ben: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Serialize Home Visit to FHIR R4 Encounter."""
    v_id = visit.get("id") or str(uuid.uuid4())
    ben_id = visit.get("beneficiary_id") or (ben.get("id") if ben else "BEN-UNLINKED")
    ben_name = visit.get("spoken_name") or (ben.get("spoken_name") if ben else "Beneficiary")
    asha_name = visit.get("asha_name") or "Kamla Devi (ASHA)"

    start_time = visit.get("confirmed_at") or visit.get("created_at") or datetime.now().isoformat()
    status = "finished" if visit.get("status") == "confirmed" else "in-progress"

    return {
        "resourceType": "Encounter",
        "id": v_id,
        "meta": {
            "versionId": "1",
            "lastUpdated": start_time,
            "profile": ["https://nrces.in/ndhm/fhir/r4/StructureDefinition/Encounter"]
        },
        "identifier": [
            {
                "system": f"{BOLOBHARO_SYSTEM}/visits",
                "value": v_id
            }
        ],
        "status": status,
        "class": {
            "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
            "code": "HH",
            "display": "home health"
        },
        "type": [
            {
                "coding": [
                    {
                        "system": SNOMED_SYSTEM,
                        "code": "410360000",
                        "display": "Home visit by community health worker (HBNC)"
                    }
                ],
                "text": f"Home Based Newborn Care Visit · Day {visit.get('observations', {}).get('baby_age_days', '3')}"
            }
        ],
        "subject": {
            "reference": f"Patient/{ben_id}",
            "display": ben_name
        },
        "participant": [
            {
                "type": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ParticipationType",
                                "code": "PPRF",
                                "display": "primary performer"
                            }
                        ]
                    }
                ],
                "individual": {
                    "display": asha_name
                }
            }
        ],
        "period": {
            "start": start_time
        }
    }


def to_fhir_observations(visit: Dict[str, Any], ben: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Serialize Visit Observations into HL7 FHIR R4 Observation resources."""
    v_id = visit.get("id") or str(uuid.uuid4())
    ben_id = visit.get("beneficiary_id") or (ben.get("id") if ben else "BEN-UNLINKED")
    ben_name = visit.get("spoken_name") or (ben.get("spoken_name") if ben else "Beneficiary")
    obs_dict = visit.get("observations") or {}
    alerts = visit.get("alerts") or []
    effective_time = visit.get("confirmed_at") or visit.get("created_at") or datetime.now().isoformat()

    fhir_obs = []

    # 1. Weight Observation (LOINC 29463-7)
    if "baby_weight_grams" in obs_dict:
        raw_w = str(obs_dict["baby_weight_grams"]).lower().replace("kg", "").replace("grams", "").strip()
        try:
            val = float(raw_w)
            unit = "kg"
            if val > 50:
                val = round(val / 1000.0, 2)
            is_lbw = val < 2.5
            fhir_obs.append({
                "resourceType": "Observation",
                "id": f"obs-{v_id}-weight",
                "status": "final",
                "category": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                "code": "vital-signs",
                                "display": "Vital Signs"
                            }
                        ]
                    }
                ],
                "code": {
                    "coding": [
                        {
                            "system": LOINC_SYSTEM,
                            "code": "29463-7",
                            "display": "Body weight"
                        }
                    ],
                    "text": "Infant Body Weight"
                },
                "subject": {"reference": f"Patient/{ben_id}", "display": ben_name},
                "encounter": {"reference": f"Encounter/{v_id}"},
                "effectiveDateTime": effective_time,
                "valueQuantity": {
                    "value": val,
                    "unit": unit,
                    "system": UCUM_SYSTEM,
                    "code": "kg"
                },
                "interpretation": [
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": "L" if is_lbw else "N",
                                "display": "Low birth weight (< 2.5 kg)" if is_lbw else "Normal"
                            }
                        ]
                    }
                ]
            })
        except Exception:
            pass

    # 2. Respiratory Rate Observation (LOINC 9279-1)
    if "respiratory_rate" in obs_dict or "chest_indrawing" in obs_dict:
        fast_breathing = any(a.get("id") == "fast_breathing" for a in alerts)
        chest_indraw = obs_dict.get("chest_indrawing") in [True, "yes", "true", "हाँ", "ಹೌದು"]
        fhir_obs.append({
            "resourceType": "Observation",
            "id": f"obs-{v_id}-respiratory",
            "status": "final",
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                            "code": "vital-signs",
                            "display": "Vital Signs"
                        }
                    ]
                }
            ],
            "code": {
                "coding": [
                    {
                        "system": LOINC_SYSTEM,
                        "code": "9279-1",
                        "display": "Respiratory rate"
                    }
                ],
                "text": "Newborn Respiratory Assessment"
            },
            "subject": {"reference": f"Patient/{ben_id}", "display": ben_name},
            "encounter": {"reference": f"Encounter/{v_id}"},
            "effectiveDateTime": effective_time,
            "valueString": "Fast Breathing (> 60/min)" if fast_breathing else ("Chest Indrawing" if chest_indraw else "Normal Respiration"),
            "interpretation": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                            "code": "A" if (fast_breathing or chest_indraw) else "N",
                            "display": "Abnormal (Urgent HBNC Danger Sign)" if (fast_breathing or chest_indraw) else "Normal"
                        }
                    ]
                }
            ]
        })

    # 3. Infant Feeding Status (LOINC 63895-7)
    feeding_val = obs_dict.get("feeding_well")
    if feeding_val is not None:
        feeds_well = feeding_val in [True, "yes", "true", "हाँ", "ಹೌದು", "feeding well", "स्तनपान कर रहा है"]
        fhir_obs.append({
            "resourceType": "Observation",
            "id": f"obs-{v_id}-feeding",
            "status": "final",
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                            "code": "social-history",
                            "display": "Social History"
                        }
                    ]
                }
            ],
            "code": {
                "coding": [
                    {
                        "system": LOINC_SYSTEM,
                        "code": "63895-7",
                        "display": "Infant feeding status"
                    }
                ],
                "text": "Exclusive Breastfeeding / Ability to Feed"
            },
            "subject": {"reference": f"Patient/{ben_id}", "display": ben_name},
            "encounter": {"reference": f"Encounter/{v_id}"},
            "effectiveDateTime": effective_time,
            "valueBoolean": feeds_well
        })

    # 4. Temperature / Hypothermia (LOINC 8310-5)
    if "temperature" in obs_dict or "body_cold" in obs_dict:
        cold = obs_dict.get("body_cold") in [True, "yes", "true", "हाँ", "ಹೌದು"]
        fhir_obs.append({
            "resourceType": "Observation",
            "id": f"obs-{v_id}-temperature",
            "status": "final",
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                            "code": "vital-signs",
                            "display": "Vital Signs"
                        }
                    ]
                }
            ],
            "code": {
                "coding": [
                    {
                        "system": LOINC_SYSTEM,
                        "code": "8310-5",
                        "display": "Body temperature"
                    }
                ],
                "text": "Body Temperature Assessment"
            },
            "subject": {"reference": f"Patient/{ben_id}", "display": ben_name},
            "encounter": {"reference": f"Encounter/{v_id}"},
            "effectiveDateTime": effective_time,
            "valueString": "Cold to touch (Hypothermia Risk)" if cold else "Warm (Normothermic)"
        })

    return fhir_obs


def to_fhir_service_request(ref: Dict[str, Any], ben: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Serialize Referral to FHIR R4 ServiceRequest."""
    ref_id = ref.get("id") or str(uuid.uuid4())
    ben_id = ref.get("beneficiary_id") or (ben.get("id") if ben else "BEN-UNLINKED")
    ben_name = ref.get("beneficiary_name") or (ben.get("spoken_name") if ben else "Beneficiary")
    urgency = ref.get("urgency_level") or "refer"
    priority = "stat" if urgency == "urgent" else "urgent"
    status = "completed" if ref.get("status") == "completed" else "active"

    return {
        "resourceType": "ServiceRequest",
        "id": ref_id,
        "meta": {
            "versionId": "1",
            "profile": ["https://nrces.in/ndhm/fhir/r4/StructureDefinition/ServiceRequest"]
        },
        "identifier": [
            {
                "system": f"{BOLOBHARO_SYSTEM}/referrals",
                "value": ref_id
            }
        ],
        "status": status,
        "intent": "order",
        "priority": priority,
        "code": {
            "coding": [
                {
                    "system": SNOMED_SYSTEM,
                    "code": "306206005",
                    "display": "Referral to medical specialist"
                }
            ],
            "text": ref.get("label") or "Urgent Clinical Danger Sign Referral"
        },
        "subject": {
            "reference": f"Patient/{ben_id}",
            "display": ben_name
        },
        "encounter": {
            "reference": f"Encounter/{ref.get('visit_id')}"
        },
        "authoredOn": ref.get("created_at") or datetime.now().isoformat(),
        "requester": {
            "display": ref.get("asha_name") or "Kamla Devi (ASHA)"
        },
        "performer": [
            {
                "display": "Community Health Centre (CHC) / ANM Supervisor"
            }
        ]
    }


def create_fhir_visit_bundle(
    visit: Dict[str, Any],
    ben: Optional[Dict[str, Any]] = None,
    hh: Optional[Dict[str, Any]] = None,
    referrals: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """Assemble a complete FHIR R4 Bundle for an ASHA Visit."""
    bundle_id = f"bundle-visit-{visit.get('id', uuid.uuid4())}"
    entries = []

    # 1. Patient
    patient = to_fhir_patient(ben or {"id": "BEN-UNLINKED", "spoken_name": visit.get("spoken_name") or "Child"}, hh)
    entries.append({
        "fullUrl": f"urn:uuid:{patient['id']}",
        "resource": patient
    })

    # 2. Encounter
    encounter = to_fhir_encounter(visit, ben)
    entries.append({
        "fullUrl": f"urn:uuid:{encounter['id']}",
        "resource": encounter
    })

    # 3. Observations
    observations = to_fhir_observations(visit, ben)
    for obs in observations:
        entries.append({
            "fullUrl": f"urn:uuid:{obs['id']}",
            "resource": obs
        })

    # 4. Service Requests (Referrals)
    for ref in (referrals or []):
        if ref.get("visit_id") == visit.get("id"):
            sr = to_fhir_service_request(ref, ben)
            entries.append({
                "fullUrl": f"urn:uuid:{sr['id']}",
                "resource": sr
            })

    return {
        "resourceType": "Bundle",
        "id": bundle_id,
        "meta": {
            "lastUpdated": datetime.now().isoformat()
        },
        "type": "collection",
        "total": len(entries),
        "entry": entries
    }


def create_population_fhir_bundle(
    patients: List[Dict[str, Any]],
    visits: List[Dict[str, Any]],
    referrals: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Assemble an ABDM population-level FHIR R4 Collection Bundle."""
    entries = []
    pat_map = {p["id"]: p for p in patients}

    for p in patients:
        f_p = to_fhir_patient(p)
        entries.append({
            "fullUrl": f"urn:uuid:{f_p['id']}",
            "resource": f_p
        })

    for v in visits:
        b = pat_map.get(v.get("beneficiary_id"))
        f_e = to_fhir_encounter(v, b)
        entries.append({
            "fullUrl": f"urn:uuid:{f_e['id']}",
            "resource": f_e
        })

        f_obs = to_fhir_observations(v, b)
        for o in f_obs:
            entries.append({
                "fullUrl": f"urn:uuid:{o['id']}",
                "resource": o
            })

    for r in referrals:
        b = pat_map.get(r.get("beneficiary_id"))
        f_sr = to_fhir_service_request(r, b)
        entries.append({
            "fullUrl": f"urn:uuid:{f_sr['id']}",
            "resource": f_sr
        })

    return {
        "resourceType": "Bundle",
        "id": f"bolobharo-population-bundle-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "meta": {
            "lastUpdated": datetime.now().isoformat()
        },
        "type": "collection",
        "total": len(entries),
        "entry": entries
    }

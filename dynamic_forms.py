"""BoloBharo V2 — Dynamic Form Builder & Adaptive Question Engine.

Enables administrators to define, version, duplicate, and publish clinical workflows
without modifying Python source code. Powers dynamic missing-field analysis,
grouped adaptive questions, and clinical rule validation.
"""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from pydantic import BaseModel, Field


SUPPORTED_FIELD_TYPES = {
    "text", "number", "date", "boolean", "single_select",
    "multi_select", "measurement", "yes_no", "structured_observation", "notes"
}


class FormFieldSchema(BaseModel):
    key: str
    label: str
    type: str = "text"
    required: bool = False
    unit: Optional[str] = None
    labels: Dict[str, str] = Field(default_factory=dict)
    allowed_values: Optional[List[str]] = None
    help_text: Optional[str] = None
    category: str = "general"  # "vital", "danger_sign", "observation", "demographic"
    keywords: Dict[str, List[str]] = Field(default_factory=dict)


class FormRuleSchema(BaseModel):
    id: str
    label: str
    when: Optional[Dict[str, Any]] = None
    any: Optional[List[Any]] = None
    all: Optional[List[Any]] = None
    level: str = "refer"  # "urgent", "refer", "counsel"
    action: str = "Refer"
    prompts: Dict[str, str] = Field(default_factory=dict)


class FormSchema(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    category: str = "clinical"
    version: int = 1
    is_active: bool = True
    fields: List[FormFieldSchema] = Field(default_factory=list)
    rules: List[FormRuleSchema] = Field(default_factory=list)
    registers: List[Dict[str, Any]] = Field(default_factory=list)


# ------------------ PRE-CONFIGURED CLINICAL TEMPLATES ------------------

def get_hbnc_template() -> FormSchema:
    """Newborn Home Visit template (based on NHM HBNC 2014 guidelines)."""
    hbnc_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forms", "hbnc.json")
    if os.path.exists(hbnc_path):
        with open(hbnc_path, encoding="utf-8") as f:
            raw = json.load(f)
            fields = []
            raw_fields = raw.get("fields", {})
            if isinstance(raw_fields, dict):
                for f_key, fld in raw_fields.items():
                    fields.append(FormFieldSchema(
                        key=f_key,
                        label=fld.get("label", f_key),
                        type=fld.get("type", "text"),
                        required=fld.get("required", False),
                        unit=fld.get("unit"),
                        labels=fld.get("labels", {}),
                        category=fld.get("group", "general"),
                        keywords=fld.get("keywords", {})
                    ))
            elif isinstance(raw_fields, list):
                for fld in raw_fields:
                    fields.append(FormFieldSchema(
                        key=fld.get("id", fld.get("key", "")),
                        label=fld.get("label", ""),
                        type=fld.get("type", "text"),
                        required=fld.get("required", False),
                        unit=fld.get("unit"),
                        labels=fld.get("labels", {}),
                        category=fld.get("group", "general"),
                        keywords=fld.get("keywords", {})
                    ))
            rules = []
            for r in raw.get("rules", []):
                rules.append(FormRuleSchema(
                    id=r["id"],
                    label=r["label"],
                    when=r.get("when"),
                    any=r.get("any"),
                    all=r.get("all"),
                    level=r.get("level", "refer"),
                    action=r.get("action", "Refer"),
                    prompts=r.get("prompts", {})
                ))
            return FormSchema(
                id="hbnc",
                title=raw.get("title", "HBNC Newborn Home Visit"),
                description="Official NHM HBNC 2014 newborn home visit and danger sign assessment.",
                category="newborn_care",
                version=1,
                fields=fields,
                rules=rules,
                registers=raw.get("registers", [])
            )
    # Fallback minimal schema
    return FormSchema(
        id="hbnc",
        title="HBNC Newborn Home Visit",
        description="Home Based Newborn Care checklist.",
        category="newborn_care",
        version=1,
        fields=[
            FormFieldSchema(key="baby_weight_grams", label="Baby weight", type="measurement", unit="kg", required=True),
            FormFieldSchema(key="breathing_fast", label="Fast breathing", type="yes_no", required=True),
            FormFieldSchema(key="feeding_well", label="Feeding well", type="yes_no", required=True),
            FormFieldSchema(key="fever", label="Fever", type="yes_no", required=True),
        ]
    )


def get_pnc_template() -> FormSchema:
    """Maternal Postnatal Care (PNC) Visit Template."""
    return FormSchema(
        id="pnc",
        title="Maternal Postnatal Visit (PNC)",
        description="Postpartum assessment for mother health, hemorrhage, sepsis, and lactation.",
        category="maternal_care",
        version=1,
        fields=[
            FormFieldSchema(key="mother_name", label="Mother name", type="text", required=True),
            FormFieldSchema(key="postpartum_day", label="Postpartum day", type="number", required=True),
            FormFieldSchema(key="mother_bleeding", label="Excessive vaginal bleeding", type="yes_no", required=True, category="danger_sign"),
            FormFieldSchema(key="mother_fever", label="High maternal fever", type="yes_no", required=True, category="danger_sign"),
            FormFieldSchema(key="foul_discharge", label="Foul-smelling lochia / discharge", type="yes_no", required=True, category="danger_sign"),
            FormFieldSchema(key="breast_engorgement", label="Severe breast pain or mastitis", type="yes_no", required=False),
            FormFieldSchema(key="ifa_tablets_consumed", label="IFA tablets consumed count", type="number", required=False),
            FormFieldSchema(key="postnatal_depression", label="Extreme fatigue or low mood", type="yes_no", required=False),
        ],
        rules=[
            FormRuleSchema(
                id="maternal_hemorrhage",
                label="Severe postpartum hemorrhage",
                when={"mother_bleeding": True},
                level="urgent",
                action="Emergency referral to CHC / District Hospital for immediate obstetric management."
            ),
            FormRuleSchema(
                id="puerperal_sepsis",
                label="Suspected puerperal sepsis",
                when={"mother_fever": True, "foul_discharge": True},
                level="urgent",
                action="Immediate referral for IV antibiotic evaluation."
            ),
        ],
        registers=[
            {
                "name": "Postnatal Care Register",
                "fields": ["mother_name", "postpartum_day", "mother_bleeding", "mother_fever", "ifa_tablets_consumed"]
            }
        ]
    )


def get_immunization_template() -> FormSchema:
    """Village Immunization Due List & Follow-up Template."""
    return FormSchema(
        id="immunization",
        title="Immunization Follow-up & Due List",
        description="National Immunization Schedule tracking for infants and children.",
        category="immunization",
        version=1,
        fields=[
            FormFieldSchema(key="child_name", label="Child name", type="text", required=True),
            FormFieldSchema(key="age_months", label="Age in months", type="number", required=True),
            FormFieldSchema(key="bcg_received", label="BCG vaccine given", type="yes_no", required=True),
            FormFieldSchema(key="opv_doses", label="OPV doses completed count", type="number", required=True),
            FormFieldSchema(key="pentavalent_doses", label="Pentavalent doses completed", type="number", required=True),
            FormFieldSchema(key="measles_mr1_received", label="MR-1 (9 months) given", type="yes_no", required=True),
            FormFieldSchema(key="vitamin_a_dose", label="Vitamin A dose given", type="yes_no", required=False),
            FormFieldSchema(key="aefi_symptoms", label="Adverse event following immunization (AEFI)", type="yes_no", required=True, category="danger_sign"),
        ],
        rules=[
            FormRuleSchema(
                id="severe_aefi",
                label="Reportable AEFI event",
                when={"aefi_symptoms": True},
                level="urgent",
                action="Notify Medical Officer and ANM immediately; document batch number."
            )
        ],
        registers=[
            {
                "name": "Village Immunization Tracking Register",
                "fields": ["child_name", "age_months", "bcg_received", "pentavalent_doses", "measles_mr1_received"]
            }
        ]
    )


def get_general_household_template() -> FormSchema:
    """General Household Health & WASH Assessment Template."""
    return FormSchema(
        id="general_household",
        title="General Household & WASH Assessment",
        description="Household demographic, sanitation, drinking water, and chronic illness screening.",
        category="community_health",
        version=1,
        fields=[
            FormFieldSchema(key="household_head", label="Head of household", type="text", required=True),
            FormFieldSchema(key="total_members", label="Total family members", type="number", required=True),
            FormFieldSchema(key="drinking_water_source", label="Primary drinking water source", type="single_select",
                            allowed_values=["Piped tap", "Handpump", "Covered well", "Open well", "Other"], required=True),
            FormFieldSchema(key="toilet_facility", label="Individual household latrine (IHHL)", type="yes_no", required=True),
            FormFieldSchema(key="persistent_cough", label="Member with cough > 2 weeks (TB screen)", type="yes_no", required=True, category="danger_sign"),
            FormFieldSchema(key="fever_cases", label="Member with unexplained fever (Malaria screen)", type="yes_no", required=True),
            FormFieldSchema(key="hypertension_screening", label="Known hypertensive patient in family", type="yes_no", required=False),
        ],
        rules=[
            FormRuleSchema(
                id="suspected_tuberculosis",
                label="Presumptive pulmonary tuberculosis",
                when={"persistent_cough": True},
                level="refer",
                action="Refer to PHC / DMC for sputum microscopy and NAAT testing."
            )
        ],
        registers=[
            {
                "name": "Village Health & Nutrition Register",
                "fields": ["household_head", "total_members", "toilet_facility", "persistent_cough"]
            }
        ]
    )


class DynamicFormManager:
    """Orchestrates dynamic form schemas, versioning, duplication, and adaptive question generation."""

    def __init__(self, db_instance: Optional[Any] = None):
        self.db = db_instance
        self.cached_forms: Dict[str, FormSchema] = {}
        self._load_default_templates()

    def _load_default_templates(self) -> None:
        """Register the 4 standard templates."""
        t_hbnc = get_hbnc_template()
        t_pnc = get_pnc_template()
        t_imm = get_immunization_template()
        t_wash = get_general_household_template()

        for t in (t_hbnc, t_pnc, t_imm, t_wash):
            self.cached_forms[t.id] = t
            if self.db:
                self.db.save_form(t.id, t.title, t.description or "", t.model_dump(), published_by="System")

    def get_form(self, form_id: str) -> Optional[FormSchema]:
        """Fetch form definition from memory cache or database."""
        if form_id in self.cached_forms:
            return self.cached_forms[form_id]
        if self.db:
            data = self.db.get_form(form_id)
            if data and "schema" in data:
                try:
                    f = FormSchema(**data["schema"])
                    self.cached_forms[form_id] = f
                    return f
                except Exception:
                    pass
        return None

    def list_forms(self) -> List[Dict[str, Any]]:
        """List summary of available active forms."""
        result = []
        for fid, f in self.cached_forms.items():
            result.append({
                "id": f.id,
                "title": f.title,
                "description": f.description,
                "category": f.category,
                "version": f.version,
                "fields_count": len(f.fields),
                "rules_count": len(f.rules),
                "is_active": f.is_active,
            })
        return result

    def save_or_update_form(self, form_data: Dict[str, Any], publisher: str = "Admin") -> FormSchema:
        """Create or update a dynamic form schema and increment version."""
        schema = FormSchema(**form_data)
        existing = self.cached_forms.get(schema.id)
        if existing:
            schema.version = existing.version + 1

        self.cached_forms[schema.id] = schema
        if self.db:
            self.db.save_form(schema.id, schema.title, schema.description or "", schema.model_dump(), published_by=publisher)
        return schema

    def duplicate_form(self, source_form_id: str, new_form_id: str, new_title: str) -> Optional[FormSchema]:
        """Duplicate an existing form schema under a new identifier."""
        source = self.get_form(source_form_id)
        if not source:
            return None
        new_schema = copy.deepcopy(source)
        new_schema.id = new_form_id
        new_schema.title = new_title
        new_schema.version = 1
        self.cached_forms[new_form_id] = new_schema
        if self.db:
            self.db.save_form(new_form_id, new_title, f"Cloned from {source_form_id}", new_schema.model_dump(), published_by="Admin")
        return new_schema

    def analyze_missing_fields(self, form_id: str, current_values: Dict[str, Any]) -> List[FormFieldSchema]:
        """Adaptive question engine: identify required or important fields still missing from the visit."""
        form = self.get_form(form_id)
        if not form:
            return []

        missing = []
        for fld in form.fields:
            val = current_values.get(fld.key)
            if val is None or val == "" or val == {}:
                # Only ask if field is marked required OR is a critical danger sign
                if fld.required or fld.category == "danger_sign":
                    missing.append(fld)
        return missing

    def evaluate_rules(self, form_id: str, values: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Evaluate applicable deterministic clinical safety rules for the given form values."""
        form = self.get_form(form_id)
        if not form:
            return []

        triggered_alerts = []

        def check_cond(field_name: str, op: str, expected_val: Any) -> bool:
            actual = values.get(field_name)
            if actual is None:
                return False
            if op == "==":
                return actual == expected_val
            if op == "!=":
                return actual != expected_val
            if op == "<":
                return actual < expected_val
            if op == "<=":
                return actual <= expected_val
            if op == ">":
                return actual > expected_val
            if op == ">=":
                return actual >= expected_val
            return False

        for r in form.rules:
            match = False

            # Check 'any' conditions (e.g. [["breathing_fast", "==", True], ["breaths_per_minute", ">=", 60]])
            if r.any:
                match = any(check_cond(c[0], c[1], c[2]) for c in r.any if len(c) == 3)
            # Check 'all' conditions
            elif r.all:
                match = all(check_cond(c[0], c[1], c[2]) for c in r.all if len(c) == 3)
            # Check 'when' dictionary
            elif r.when:
                match = True
                for k, expected_v in r.when.items():
                    actual_v = values.get(k)
                    if isinstance(expected_v, dict):
                        if "<" in expected_v and not (actual_v is not None and actual_v < expected_v["<"]):
                            match = False; break
                        if "<=" in expected_v and not (actual_v is not None and actual_v <= expected_v["<="]):
                            match = False; break
                        if ">=" in expected_v and not (actual_v is not None and actual_v >= expected_v[">="]):
                            match = False; break
                        if ">" in expected_v and not (actual_v is not None and actual_v > expected_v[">"]):
                            match = False; break
                    elif actual_v != expected_v:
                        match = False
                        break

            if match:
                triggered_alerts.append({
                    "id": r.id,
                    "label": r.label,
                    "level": r.level,
                    "action": r.action,
                    "prompts": r.prompts
                })
        return triggered_alerts

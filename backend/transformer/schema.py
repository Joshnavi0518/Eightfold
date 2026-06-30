"""Canonical schema + default runtime config."""
from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field


# ---------- Canonical (internal) record ----------
class SkillEntry(BaseModel):
    name: str
    confidence: float = 1.0
    sources: List[str] = []


class ExperienceEntry(BaseModel):
    company: Optional[str] = None
    title: Optional[str] = None
    start: Optional[str] = None  # YYYY-MM
    end: Optional[str] = None    # YYYY-MM or "present"
    summary: Optional[str] = None


class EducationEntry(BaseModel):
    institution: Optional[str] = None
    degree: Optional[str] = None
    field: Optional[str] = None
    end_year: Optional[int] = None


class ProvenanceEntry(BaseModel):
    field: str
    source: str  # e.g. "recruiter_csv", "ats_json", "resume", "notes"
    method: str  # e.g. "direct", "regex", "merge:max_confidence"


class CanonicalProfile(BaseModel):
    candidate_id: str
    full_name: Optional[str] = None
    emails: List[str] = []
    phones: List[str] = []
    location: Dict[str, Optional[str]] = Field(default_factory=lambda: {"city": None, "region": None, "country": None})
    links: Dict[str, Any] = Field(default_factory=lambda: {"linkedin": None, "github": None, "portfolio": None, "other": []})
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[SkillEntry] = []
    experience: List[ExperienceEntry] = []
    education: List[EducationEntry] = []
    provenance: List[ProvenanceEntry] = []
    overall_confidence: float = 0.0


# ---------- Default runtime projection config ----------
# Mirrors the example in the spec (canonical default output).
DEFAULT_CONFIG: Dict[str, Any] = {
    "fields": [
        {"path": "candidate_id", "type": "string", "required": True},
        {"path": "full_name", "type": "string"},
        {"path": "emails", "type": "string[]"},
        {"path": "phones", "type": "string[]", "normalize": "E164"},
        {"path": "location", "type": "object"},
        {"path": "links", "type": "object"},
        {"path": "headline", "type": "string"},
        {"path": "years_experience", "type": "number"},
        {"path": "skills", "from": "skills", "type": "object[]", "normalize": "canonical"},
        {"path": "experience", "type": "object[]"},
        {"path": "education", "type": "object[]"},
    ],
    "include_provenance": True,
    "include_confidence": True,
    "on_missing": "null",  # null | omit | error
}


# Example custom config used in the spec.
EXAMPLE_CUSTOM_CONFIG: Dict[str, Any] = {
    "fields": [
        {"path": "full_name", "type": "string", "required": True},
        {"path": "primary_email", "from": "emails[0]", "type": "string", "required": True},
        {"path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164"},
        {"path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical"},
    ],
    "include_confidence": True,
    "on_missing": "null",
}

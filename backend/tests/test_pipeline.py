"""Pytest tests for the pipeline. Covers gold profile + edge cases."""
import json
from pathlib import Path

import pytest

from transformer.pipeline import Pipeline
from transformer.schema import DEFAULT_CONFIG
from transformer.normalizers import normalize_phone, normalize_date, normalize_country, parse_location, canonicalize_skill


SAMPLES = Path(__file__).parent.parent / "samples"


def _read(name):
    return (SAMPLES / name).read_text(encoding="utf-8")


# ---------- Normalizers ----------
def test_phone_e164_local_us():
    assert normalize_phone("(415) 555-0142") == "+14155550142"


def test_phone_e164_already_intl():
    assert normalize_phone("+44 20 7946 0958") == "+442079460958"


def test_phone_garbage_returns_none():
    assert normalize_phone("") is None
    assert normalize_phone("not a phone") is None


def test_date_yyyy_mm():
    assert normalize_date("2021-04") == "2021-04"
    assert normalize_date("April 2021") == "2021-04"
    assert normalize_date("4/2021") == "2021-04"
    assert normalize_date("present") == "present"
    assert normalize_date("garbage") is None


def test_country_iso():
    assert normalize_country("USA") == "US"
    assert normalize_country("United States") == "US"
    assert normalize_country("UK") == "GB"
    assert normalize_country("zz") == "ZZ"  # 2-letter passthrough


def test_parse_location_3_parts():
    loc = parse_location("San Francisco, CA, USA")
    assert loc["city"] == "San Francisco"
    assert loc["country"] == "US"


def test_skill_canonical():
    assert canonicalize_skill("js") == "JavaScript"
    assert canonicalize_skill("k8s") == "Kubernetes"
    assert canonicalize_skill("Python") == "Python"


# ---------- Pipeline: full sample run ----------
def test_pipeline_full_sample_default_config():
    p = Pipeline()
    result = p.run({
        "recruiter_csv": _read("recruiter.csv"),
        "ats_json": _read("ats.json"),
        "resume": _read("resume.txt"),
        "notes": _read("notes.txt"),
    })
    assert result["ok"], result["errors"]
    out = result["output"]
    assert out["full_name"] == "Jane Doe" or out["full_name"] == "Jane A. Doe"
    assert "jane.doe@acme.io" in out["emails"]
    assert "+14155550142" in out["phones"]
    assert out["location"]["country"] == "US"
    skill_names = [s["name"] for s in out["skills"]]
    assert "Python" in skill_names
    assert "Kubernetes" in skill_names  # canonicalised from k8s
    # sources used >= 3
    assert len(result["sources_used"]) >= 3
    # provenance recorded
    assert any(p["field"] == "candidate_id" for p in result["canonical"]["provenance"])
    assert 0.5 < out["overall_confidence"] <= 1.0


def test_pipeline_custom_config_projection():
    p = Pipeline()
    cfg = json.loads(_read("custom_config.json"))
    result = p.run({
        "recruiter_csv": _read("recruiter.csv"),
        "ats_json": _read("ats.json"),
        "resume": _read("resume.txt"),
    }, cfg)
    assert result["ok"], result["errors"]
    out = result["output"]
    assert "full_name" in out
    assert "primary_email" in out and out["primary_email"]
    assert "phone" in out and out["phone"].startswith("+")
    assert isinstance(out["skills"], list) and all(isinstance(s, str) for s in out["skills"])
    assert "overall_confidence" in out  # include_confidence


# ---------- Edge cases ----------
def test_missing_source_does_not_crash():
    p = Pipeline()
    result = p.run({"recruiter_csv": None, "ats_json": None, "resume": _read("resume.txt"), "notes": None})
    assert result["ok"] or result["errors"]
    assert result["output"] is not None


def test_garbage_json_does_not_crash():
    p = Pipeline()
    result = p.run({"ats_json": "{not valid json{{"}, DEFAULT_CONFIG)
    # extractor gracefully returns nothing -> empty canonical
    assert result["output"] is not None


def test_all_empty_sources():
    p = Pipeline()
    result = p.run({"recruiter_csv": "", "ats_json": "", "resume": "", "notes": ""})
    assert result["output"] is not None
    assert result["output"]["candidate_id"]  # still produces an id


def test_on_missing_error_strategy():
    p = Pipeline()
    cfg = {
        "fields": [
            {"path": "full_name", "type": "string", "required": True},
            {"path": "primary_email", "from": "emails[0]", "type": "string", "required": True},
        ],
        "on_missing": "error",
    }
    # No source provides anything -> should fail with error
    result = p.run({}, cfg)
    assert not result["ok"]
    assert result["errors"]


def test_conflict_resolution_prefers_higher_trust():
    """ATS says 'Jane Doe', CSV says 'Jane A. Doe' - ATS trust=0.95 > CSV=0.85."""
    p = Pipeline()
    result = p.run({
        "ats_json": _read("ats.json"),
        "recruiter_csv": _read("recruiter.csv"),
    })
    assert result["output"]["full_name"] == "Jane Doe"


def test_provenance_traceability():
    p = Pipeline()
    result = p.run({
        "ats_json": _read("ats.json"),
        "recruiter_csv": _read("recruiter.csv"),
        "resume": _read("resume.txt"),
        "notes": _read("notes.txt"),
    })
    fields_with_prov = {pr["field"] for pr in result["canonical"]["provenance"]}
    assert "full_name" in fields_with_prov
    assert "emails" in fields_with_prov
    assert "skills" in fields_with_prov


def test_deterministic():
    """Same inputs -> identical output."""
    p = Pipeline()
    sources = {
        "ats_json": _read("ats.json"),
        "recruiter_csv": _read("recruiter.csv"),
    }
    a = p.run(sources)
    b = p.run(sources)
    assert json.dumps(a["output"], sort_keys=True) == json.dumps(b["output"], sort_keys=True)
    assert a["canonical"]["candidate_id"] == b["canonical"]["candidate_id"]

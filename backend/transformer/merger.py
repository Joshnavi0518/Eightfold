"""Merger: combines per-source partials into one canonical record.

Strategy (deterministic):
- For singular scalars (full_name, headline, years_experience, location, links):
  pick the value from the highest-trust source that has it; tie-break by source order.
- For collections (emails, phones, skills, experience, education):
  union with de-duplication on a stable key.
- Provenance is recorded per top-level field.
- Confidence per field is a function of source trust + cross-source agreement.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple
import hashlib

from .normalizers import canonicalize_skill


# Higher = more trustworthy for canonical fields.
SOURCE_TRUST = {
    "ats_json": 0.95,
    "recruiter_csv": 0.85,
    "resume": 0.75,
    "notes": 0.55,
    "github": 0.80,
    "linkedin": 0.80,
}


def _stable_id(name: Optional[str], emails: List[str]) -> str:
    seed = (name or "").strip().lower() + "|" + ",".join(sorted([e.lower() for e in emails]))
    h = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]
    return f"cand_{h}"


def _trust(src: str) -> float:
    return SOURCE_TRUST.get(src, 0.5)


def merge_partials(partials: List[Tuple[Dict[str, Any], str]]) -> Dict[str, Any]:
    """Merge a list of (partial_record, source_name) into a single canonical dict."""
    # Sort by trust desc so first-write-wins maps to most-trusted source for singulars
    ordered = sorted(partials, key=lambda x: -_trust(x[1]))

    final: Dict[str, Any] = {
        "candidate_id": "",
        "full_name": None,
        "emails": [],
        "phones": [],
        "location": {"city": None, "region": None, "country": None},
        "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
        "headline": None,
        "years_experience": None,
        "skills": [],
        "experience": [],
        "education": [],
        "provenance": [],
        "overall_confidence": 0.0,
    }
    provenance: List[Dict[str, str]] = []

    # Singular scalar fields
    singular = ["full_name", "headline", "years_experience"]
    for field in singular:
        for p, src in ordered:
            if p.get(field) not in (None, "", []):
                final[field] = p[field]
                provenance.append({"field": field, "source": src, "method": "max_trust"})
                break

    # Location: prefer the one with the most filled keys, tie-break by trust
    best_loc = None; best_loc_src = None; best_score = -1
    for p, src in ordered:
        loc = p.get("location")
        if not isinstance(loc, dict):
            continue
        score = sum(1 for v in loc.values() if v)
        if score > best_score:
            best_score = score
            best_loc = loc
            best_loc_src = src
    if best_loc:
        final["location"] = {**final["location"], **{k: v for k, v in best_loc.items() if v}}
        provenance.append({"field": "location", "source": best_loc_src, "method": "richest"})

    # Links: union, prefer first non-null per slot
    others: List[str] = []
    link_sources: Dict[str, str] = {}
    for p, src in ordered:
        links = p.get("links")
        if not isinstance(links, dict):
            continue
        for k in ("linkedin", "github", "portfolio"):
            if not final["links"][k] and links.get(k):
                final["links"][k] = links[k]
                link_sources[k] = src
        for u in links.get("other", []) or []:
            if u not in others:
                others.append(u)
    final["links"]["other"] = others
    if any([final["links"]["linkedin"], final["links"]["github"], final["links"]["portfolio"], others]):
        for k, src in link_sources.items():
            provenance.append({"field": f"links.{k}", "source": src, "method": "first"})

    # Collections: emails / phones (preserve order; primary = highest trust first)
    def union_list(field: str, normalize_key=lambda x: x.lower()) -> None:
        seen = set()
        result: List[str] = []
        result_sources: List[str] = []
        for p, src in ordered:
            for v in p.get(field, []) or []:
                k = normalize_key(v)
                if k and k not in seen:
                    seen.add(k); result.append(v); result_sources.append(src)
        final[field] = result
        if result:
            # Provenance records the source of the *primary* (index 0)
            provenance.append({"field": field, "source": result_sources[0], "method": "union"})

    union_list("emails")
    union_list("phones")

    # Skills: merge with confidence boost on cross-source agreement
    skill_map: Dict[str, Dict[str, Any]] = {}
    for p, src in ordered:
        for s in p.get("skills", []) or []:
            name = canonicalize_skill(s["name"]) if isinstance(s, dict) else canonicalize_skill(str(s))
            if not name:
                continue
            key = name.lower()
            entry = skill_map.get(key)
            if not entry:
                conf = s.get("confidence", 0.7) if isinstance(s, dict) else 0.7
                entry = {"name": name, "confidence": conf * _trust(src), "sources": [src]}
                skill_map[key] = entry
            else:
                if src not in entry["sources"]:
                    entry["sources"].append(src)
                    # Cross-source agreement boost (capped)
                    entry["confidence"] = min(0.99, entry["confidence"] + 0.1)
    final["skills"] = sorted(
        [{"name": v["name"], "confidence": round(v["confidence"], 3), "sources": v["sources"]} for v in skill_map.values()],
        key=lambda x: (-x["confidence"], x["name"]),
    )
    if final["skills"]:
        provenance.append({"field": "skills", "source": "merge", "method": "union_with_boost"})

    # Experience: union by (company, title, start)
    exp_seen = set(); exp_out = []
    exp_src_first = None
    for p, src in ordered:
        for e in p.get("experience", []) or []:
            key = (
                (e.get("company") or "").lower().strip(),
                (e.get("title") or "").lower().strip(),
                (e.get("start") or "").strip(),
            )
            if key in exp_seen:
                continue
            exp_seen.add(key); exp_out.append(e)
            if exp_src_first is None:
                exp_src_first = src
    final["experience"] = exp_out
    if exp_out:
        provenance.append({"field": "experience", "source": exp_src_first, "method": "union"})

    # Education: union by (institution, degree, end_year)
    edu_seen = set(); edu_out = []
    edu_src_first = None
    for p, src in ordered:
        for e in p.get("education", []) or []:
            key = (
                (e.get("institution") or "").lower().strip(),
                (e.get("degree") or "").lower().strip(),
                str(e.get("end_year") or "").strip(),
            )
            if key in edu_seen:
                continue
            edu_seen.add(key); edu_out.append(e)
            if edu_src_first is None:
                edu_src_first = src
    final["education"] = edu_out
    if edu_out:
        provenance.append({"field": "education", "source": edu_src_first, "method": "union"})

    # Candidate ID
    final["candidate_id"] = _stable_id(final.get("full_name"), final.get("emails") or [])
    provenance.append({"field": "candidate_id", "source": "derived", "method": "sha1(name|emails)"})

    final["provenance"] = provenance
    final["overall_confidence"] = compute_overall_confidence(final, partials)
    return final


def compute_overall_confidence(record: Dict[str, Any], partials: List[Tuple[Dict[str, Any], str]]) -> float:
    """Confidence = field-coverage weighted by source trust + cross-source corroboration."""
    if not partials:
        return 0.0
    # Field coverage (presence of canonical singular fields)
    expected = ["full_name", "emails", "phones", "location", "headline", "skills", "experience"]
    filled = 0
    for f in expected:
        v = record.get(f)
        if isinstance(v, list) and v:
            filled += 1
        elif isinstance(v, dict) and any(v.values()):
            filled += 1
        elif v not in (None, "", []):
            filled += 1
    coverage = filled / len(expected)

    # Avg source trust
    avg_trust = sum(_trust(src) for _, src in partials) / max(1, len(partials))

    # Multi-source bonus
    sources_with_data = {src for p, src in partials if p}
    multi = min(0.15, 0.05 * (len(sources_with_data) - 1))

    return round(min(1.0, 0.5 * coverage + 0.4 * avg_trust + multi), 3)

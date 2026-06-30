"""Extractors: turn raw source data into partial canonical records.

Each extractor returns: (partial_dict, source_name).
The merger then combines partials with conflict resolution + provenance.
"""
from __future__ import annotations
import csv
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .normalizers import (
    canonicalize_skill,
    extract_year,
    normalize_country,
    normalize_date,
    normalize_phone,
    parse_location,
)


# ---------- Helpers ----------
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"\+?\d[\d\-\s().]{7,}\d")
_URL_RE = re.compile(r"https?://[^\s,;]+", re.IGNORECASE)


def _classify_link(url: str) -> str:
    u = url.lower()
    if "linkedin.com" in u:
        return "linkedin"
    if "github.com" in u:
        return "github"
    return "portfolio_or_other"


def _looks_like_phone(candidate: str) -> bool:
    """Filter out common date-like ranges accidentally matched as phone numbers."""
    s = (candidate or "").strip()
    if not s:
        return False
    if re.search(r"(19|20)\d{2}\s*[-/]\s*\d{1,2}.*(19|20)\d{2}\s*[-/]\s*\d{1,2}", s):
        return False
    if re.search(r"\b(19|20)\d{2}\s*[-/]\s*\d{1,2}\b", s):
        return False
    return True


# ---------- Recruiter CSV ----------
def extract_recruiter_csv(content: str) -> Tuple[Dict[str, Any], str]:
    """CSV with columns: name,email,phone,current_company,title (header may vary in case)."""
    out: Dict[str, Any] = {}
    if not content or not content.strip():
        return out, "recruiter_csv"
    try:
        reader = csv.DictReader(io.StringIO(content))
        rows = list(reader)
    except Exception:
        return out, "recruiter_csv"
    if not rows:
        return out, "recruiter_csv"
    row = {(k or "").strip().lower(): (v or "").strip() for k, v in rows[0].items()}
    if row.get("name"):
        out["full_name"] = row["name"]
    if row.get("email"):
        out["emails"] = [row["email"].lower()]
    if row.get("phone"):
        ph = normalize_phone(row["phone"])
        if ph:
            out["phones"] = [ph]
    title = row.get("title")
    company = row.get("current_company") or row.get("company")
    if title or company:
        out["experience"] = [{
            "company": company or None,
            "title": title or None,
            "start": None, "end": "present", "summary": None,
        }]
        if title:
            out["headline"] = title
    if row.get("location"):
        out["location"] = parse_location(row["location"])
    return out, "recruiter_csv"


# ---------- ATS JSON ----------
# ATS uses DIFFERENT field names than ours - we map them.
_ATS_KEY_MAP = {
    "candidateName": "full_name", "name": "full_name", "fullName": "full_name",
    "emailAddress": "email", "email": "email",
    "phoneNumber": "phone", "phone": "phone", "mobile": "phone",
    "currentRole": "title", "jobTitle": "title", "title": "title",
    "currentEmployer": "company", "company": "company", "employer": "company",
    "totalExperienceYears": "years_experience", "yearsExperience": "years_experience",
    "location": "location", "city": "city", "country": "country",
    "linkedinUrl": "linkedin", "linkedIn": "linkedin",
    "githubUrl": "github", "github": "github",
    "skills": "skills", "skillSet": "skills",
    "summary": "summary", "headline": "headline", "about": "headline",
}


def extract_ats_json(content: Any) -> Tuple[Dict[str, Any], str]:
    out: Dict[str, Any] = {}
    if not content:
        return out, "ats_json"
    try:
        data = json.loads(content) if isinstance(content, str) else content
    except Exception:
        return out, "ats_json"
    if not isinstance(data, dict):
        return out, "ats_json"

    # Build lookup with case-insensitive matches
    flat = {k: v for k, v in data.items()}
    mapped: Dict[str, Any] = {}
    for k, v in flat.items():
        canon = _ATS_KEY_MAP.get(k) or _ATS_KEY_MAP.get(k[:1].lower() + k[1:])
        if canon:
            mapped[canon] = v

    if mapped.get("full_name"):
        out["full_name"] = str(mapped["full_name"]).strip()
    if mapped.get("email"):
        out["emails"] = [str(mapped["email"]).strip().lower()]
    if mapped.get("phone"):
        ph = normalize_phone(str(mapped["phone"]))
        if ph:
            out["phones"] = [ph]
    if mapped.get("headline"):
        out["headline"] = str(mapped["headline"]).strip()
    elif mapped.get("title"):
        out["headline"] = str(mapped["title"]).strip()
    if isinstance(mapped.get("years_experience"), (int, float)):
        out["years_experience"] = float(mapped["years_experience"])

    # Location
    loc: Dict[str, Optional[str]] = {"city": None, "region": None, "country": None}
    if isinstance(mapped.get("location"), str):
        loc = parse_location(mapped["location"])
    elif isinstance(mapped.get("location"), dict):
        l = mapped["location"]
        loc["city"] = l.get("city")
        loc["region"] = l.get("region") or l.get("state")
        loc["country"] = normalize_country(l.get("country"))
    if mapped.get("city") and not loc["city"]:
        loc["city"] = mapped["city"]
    if mapped.get("country") and not loc["country"]:
        loc["country"] = normalize_country(mapped["country"])
    if any(loc.values()):
        out["location"] = loc

    # Links
    links: Dict[str, Any] = {"linkedin": None, "github": None, "portfolio": None, "other": []}
    if mapped.get("linkedin"):
        links["linkedin"] = mapped["linkedin"]
    if mapped.get("github"):
        links["github"] = mapped["github"]
    if any(links.values()):
        out["links"] = links

    # Skills
    raw_skills = mapped.get("skills")
    if isinstance(raw_skills, list):
        out["skills"] = [{"name": canonicalize_skill(str(s)), "confidence": 0.9} for s in raw_skills if s]

    # Experience
    exp_list = data.get("workHistory") or data.get("experience") or data.get("positions")
    if isinstance(exp_list, list):
        items = []
        for e in exp_list:
            if not isinstance(e, dict):
                continue
            items.append({
                "company": e.get("company") or e.get("employer"),
                "title": e.get("title") or e.get("role"),
                "start": normalize_date(e.get("start") or e.get("startDate") or e.get("from")),
                "end": normalize_date(e.get("end") or e.get("endDate") or e.get("to")),
                "summary": e.get("summary") or e.get("description"),
            })
        if items:
            out["experience"] = items
    elif mapped.get("company") or mapped.get("title"):
        out["experience"] = [{
            "company": mapped.get("company"), "title": mapped.get("title"),
            "start": None, "end": "present", "summary": None,
        }]

    # Education
    edu_list = data.get("education")
    if isinstance(edu_list, list):
        items = []
        for e in edu_list:
            if not isinstance(e, dict):
                continue
            items.append({
                "institution": e.get("institution") or e.get("school"),
                "degree": e.get("degree"),
                "field": e.get("field") or e.get("major"),
                "end_year": extract_year(e.get("endYear") or e.get("graduationYear") or e.get("end")),
            })
        if items:
            out["education"] = items
    return out, "ats_json"


# ---------- Resume (free text) ----------
_DEGREE_RE = re.compile(
    r"\b(B\.?Sc\.?|B\.?Tech\.?|B\.?E\.?|B\.?A\.?|M\.?Sc\.?|M\.?Tech\.?|M\.?S\.?|M\.?A\.?|MBA|Ph\.?D\.?|Bachelor[^,]*|Master[^,]*|Doctor[^,]*)\b",
    re.IGNORECASE,
)
_SKILL_HINT_RE = re.compile(r"^\s*(skills|technical skills|technologies)\s*:?\s*$", re.IGNORECASE)
_EXP_HINT_RE = re.compile(r"^\s*(experience|work experience|employment)\s*:?\s*$", re.IGNORECASE)
_EDU_HINT_RE = re.compile(r"^\s*(education|academic background)\s*:?\s*$", re.IGNORECASE)


def extract_resume_text(content: str) -> Tuple[Dict[str, Any], str]:
    out: Dict[str, Any] = {}
    if not content or not content.strip():
        return out, "resume"
    text = content.replace("\r\n", "\n")
    lines = [ln.rstrip() for ln in text.split("\n")]

    # Name = first non-empty line if it looks like 2-4 capitalised tokens
    for ln in lines[:6]:
        if not ln.strip():
            continue
        toks = ln.strip().split()
        if 2 <= len(toks) <= 4 and all(t[:1].isupper() for t in toks if t):
            out["full_name"] = ln.strip()
            break

    # Emails / phones / urls anywhere
    emails = sorted({m.group(0).lower() for m in _EMAIL_RE.finditer(text)})
    if emails:
        out["emails"] = emails
    phones_raw = _PHONE_RE.findall(text)
    norm_phones = []
    seen = set()
    for p in phones_raw:
        if not _looks_like_phone(p):
            continue
        n = normalize_phone(p)
        if n and n not in seen:
            seen.add(n)
            norm_phones.append(n)
    if norm_phones:
        out["phones"] = norm_phones

    urls = _URL_RE.findall(text)
    if urls:
        links: Dict[str, Any] = {"linkedin": None, "github": None, "portfolio": None, "other": []}
        for u in urls:
            u = u.rstrip(").,;")
            kind = _classify_link(u)
            if kind in ("linkedin", "github") and not links[kind]:
                links[kind] = u
            else:
                links["other"].append(u)
        out["links"] = links

    # Section parsing
    section: Optional[str] = None
    skills: List[str] = []
    exp_lines: List[str] = []
    edu_lines: List[str] = []
    for ln in lines:
        if _SKILL_HINT_RE.match(ln):
            section = "skills"; continue
        if _EXP_HINT_RE.match(ln):
            section = "experience"; continue
        if _EDU_HINT_RE.match(ln):
            section = "education"; continue
        if not ln.strip():
            section = None; continue
        if section == "skills":
            for tok in re.split(r"[,/|]", ln):
                tok = tok.strip("•- 	")
                if tok and 1 < len(tok) <= 40:
                    skills.append(tok)
        elif section == "experience":
            exp_lines.append(ln.strip("•- 	"))
        elif section == "education":
            edu_lines.append(ln.strip("•- 	"))

    if skills:
        seen2 = set(); skill_objs = []
        for s in skills:
            canon = canonicalize_skill(s)
            key = canon.lower()
            if key not in seen2 and canon:
                seen2.add(key)
                skill_objs.append({"name": canon, "confidence": 0.7})
        out["skills"] = skill_objs

    if exp_lines:
        items = []
        for ln in exp_lines:
            # Patterns: "Title at Company (YYYY-MM - YYYY-MM)" or "Company - Title - dates"
            m = re.search(
                r"(?P<title>[A-Z][\w \-/&]+)\s+at\s+(?P<company>[A-Z][\w \-/&,.]+?)\s*[\(\[]?(?P<start>[\w/-]+)\s*[-–to]+\s*(?P<end>[\w/-]+)\)?",
                ln,
            )
            if m:
                items.append({
                    "company": m.group("company").strip().rstrip(","),
                    "title": m.group("title").strip(),
                    "start": normalize_date(m.group("start")),
                    "end": normalize_date(m.group("end")),
                    "summary": None,
                })
                continue
            # company - title - dates
            parts = [p.strip() for p in ln.split(" - ") if p.strip()]
            if len(parts) >= 2:
                start = end = None
                if len(parts) >= 3:
                    rng = parts[2]
                    rm = re.search(r"([\w/-]+)\s*(?:-|–|to)\s*([\w/-]+)", rng)
                    if rm:
                        start = normalize_date(rm.group(1))
                        end = normalize_date(rm.group(2))
                items.append({
                    "company": parts[0], "title": parts[1],
                    "start": start, "end": end or "present", "summary": None,
                })
        if items:
            out["experience"] = items

    if edu_lines:
        items = []
        for ln in edu_lines:
            deg = None
            m = _DEGREE_RE.search(ln)
            if m:
                deg = m.group(0)
            yr = extract_year(ln)
            inst = re.sub(_DEGREE_RE, "", ln)
            inst = re.sub(r"\b(19|20)\d{2}\b", "", inst).strip(" ,-—–")
            items.append({
                "institution": inst or None,
                "degree": deg,
                "field": None,
                "end_year": yr,
            })
        if items:
            out["education"] = items

    # years_experience: sum from experience if dates available
    if out.get("experience"):
        years = _estimate_years(out["experience"])
        if years is not None:
            out["years_experience"] = years
    return out, "resume"


def _estimate_years(experience: List[dict]) -> Optional[float]:
    months = 0
    counted = False
    for e in experience:
        s, en = e.get("start"), e.get("end")
        if not s:
            continue
        try:
            sy, sm = map(int, s.split("-")[:2])
        except Exception:
            continue
        if en == "present" or not en:
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            ey, em = now.year, now.month
        else:
            try:
                ey, em = map(int, en.split("-")[:2])
            except Exception:
                continue
        diff = (ey - sy) * 12 + (em - sm)
        if diff > 0:
            months += diff
            counted = True
    if not counted:
        return None
    return round(months / 12.0, 1)


# ---------- Recruiter notes (.txt free text) ----------
def extract_recruiter_notes(content: str) -> Tuple[Dict[str, Any], str]:
    out: Dict[str, Any] = {}
    if not content or not content.strip():
        return out, "notes"
    text = content
    # Try "name:" style hints
    m = re.search(r"name\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if m:
        out["full_name"] = m.group(1).strip().splitlines()[0].strip()
    emails = sorted({m.group(0).lower() for m in _EMAIL_RE.finditer(text)})
    if emails:
        out["emails"] = emails
    phones_raw = _PHONE_RE.findall(text)
    phones: List[str] = []
    seen = set()
    for p in phones_raw:
        if not _looks_like_phone(p):
            continue
        n = normalize_phone(p)
        if n and n not in seen:
            seen.add(n); phones.append(n)
    if phones:
        out["phones"] = phones
    # Skills hinted by "skills:" line
    m = re.search(r"skills?\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if m:
        tokens = [t.strip() for t in re.split(r"[,/|]", m.group(1)) if t.strip()]
        if tokens:
            out["skills"] = [{"name": canonicalize_skill(t), "confidence": 0.5} for t in tokens]
    # Years hinted by "X years"
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:\+)?\s*years?(?:\s+of\s+experience)?", text, re.IGNORECASE)
    if m:
        out["years_experience"] = float(m.group(1))
    # Location hinted by "location: ..."
    m = re.search(r"location\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if m:
        out["location"] = parse_location(m.group(1).strip().splitlines()[0])
    # Headline hint by "current role" or "title"
    m = re.search(r"(?:current\s+role|title|headline)\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if m:
        out["headline"] = m.group(1).strip().splitlines()[0].strip()
    return out, "notes"


# ---------- Auto-detect ----------
def detect_and_extract(name: str, content: str) -> Tuple[Dict[str, Any], str]:
    """Best-effort detection by filename extension and a content sniff."""
    n = (name or "").lower()
    c = (content or "").lstrip()
    if n.endswith(".csv") or ("," in c.split("\n", 1)[0] and "email" in c.lower()[:200]):
        return extract_recruiter_csv(content)
    if n.endswith(".json") or c.startswith("{") or c.startswith("["):
        return extract_ats_json(content)
    if n.endswith(".txt") and ("recruiter" in n or "note" in n):
        return extract_recruiter_notes(content)
    # Default: treat as resume text
    return extract_resume_text(content)

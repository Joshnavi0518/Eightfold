"""Deterministic normalizers: phone (E.164), date (YYYY-MM), country (ISO-3166 alpha-2), skills."""
from __future__ import annotations
import re
from typing import Optional, Tuple


# ---------- Phone ----------
# Minimal country detection by leading prefix. Default to US (+1) for 10-digit local.
_PHONE_PREFIXES = [
    ("+1", "1"),    # US/CA
    ("+44", "44"),  # UK
    ("+91", "91"),  # IN
    ("+49", "49"),  # DE
    ("+33", "33"),  # FR
    ("+81", "81"),  # JP
    ("+86", "86"),  # CN
    ("+61", "61"),  # AU
]


def normalize_phone(raw: Optional[str], default_country: str = "+1") -> Optional[str]:
    if not raw:
        return None
    s = raw.strip()
    if not s:
        return None
    has_plus = s.startswith("+")
    digits = re.sub(r"\D", "", s)
    if not digits:
        return None
    if has_plus:
        return "+" + digits
    # Detect known prefixes
    for plus, code in _PHONE_PREFIXES:
        if digits.startswith(code) and len(digits) >= len(code) + 7:
            return "+" + digits
    # 10-digit local -> assume default country
    if len(digits) == 10:
        return default_country + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    # Fallback: prepend "+" to make it deterministic
    return "+" + digits


# ---------- Date ----------
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def normalize_date(raw: Optional[str]) -> Optional[str]:
    """Normalize a date string to YYYY-MM. Returns 'present' for current/now/present."""
    if not raw:
        return None
    s = str(raw).strip().lower()
    if not s:
        return None
    if s in {"present", "now", "current", "today"}:
        return "present"
    # YYYY-MM or YYYY-MM-DD
    m = re.match(r"^(\d{4})[-/](\d{1,2})", s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}"
    # Mon YYYY
    m = re.match(r"^([a-z]+)\.?\s+(\d{4})$", s)
    if m and m.group(1) in _MONTHS:
        return f"{int(m.group(2)):04d}-{_MONTHS[m.group(1)]:02d}"
    # MM/YYYY
    m = re.match(r"^(\d{1,2})[/-](\d{4})$", s)
    if m:
        mo, y = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return f"{y:04d}-{mo:02d}"
    # Bare YYYY
    m = re.match(r"^(\d{4})$", s)
    if m:
        return f"{int(m.group(1)):04d}-01"
    return None


def extract_year(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    m = re.search(r"(19|20)\d{2}", str(raw))
    return int(m.group(0)) if m else None


# ---------- Country (ISO-3166 alpha-2) ----------
_COUNTRY_MAP = {
    "us": "US", "usa": "US", "u.s.": "US", "u.s.a.": "US", "united states": "US",
    "united states of america": "US", "america": "US",
    "uk": "GB", "u.k.": "GB", "england": "GB", "great britain": "GB",
    "united kingdom": "GB", "britain": "GB",
    "in": "IN", "india": "IN", "bharat": "IN",
    "de": "DE", "germany": "DE", "deutschland": "DE",
    "fr": "FR", "france": "FR",
    "jp": "JP", "japan": "JP",
    "cn": "CN", "china": "CN",
    "ca": "CA", "canada": "CA",
    "au": "AU", "australia": "AU",
    "sg": "SG", "singapore": "SG",
    "nl": "NL", "netherlands": "NL", "holland": "NL",
    "br": "BR", "brazil": "BR",
    "mx": "MX", "mexico": "MX",
    "es": "ES", "spain": "ES",
    "it": "IT", "italy": "IT",
    "ie": "IE", "ireland": "IE",
}

# US state -> infer country
_US_STATES = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in",
    "ia", "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv",
    "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn",
    "tx", "ut", "vt", "va", "wa", "wv", "wi", "wy",
}


def normalize_country(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = str(raw).strip().lower().rstrip(".")
    if not s:
        return None
    if s in _COUNTRY_MAP:
        return _COUNTRY_MAP[s]
    # 2-letter all-caps already? Accept if plausible
    if len(s) == 2 and s.isalpha():
        return s.upper()
    return None


def parse_location(raw: Optional[str]) -> dict:
    """Parse 'City, Region, Country' or 'City, Country' free text."""
    result = {"city": None, "region": None, "country": None}
    if not raw:
        return result
    parts = [p.strip() for p in str(raw).split(",") if p.strip()]
    if not parts:
        return result
    if len(parts) == 1:
        # could be city OR country
        c = normalize_country(parts[0])
        if c:
            result["country"] = c
        else:
            result["city"] = parts[0]
        return result
    if len(parts) == 2:
        result["city"] = parts[0]
        c = normalize_country(parts[1])
        if c:
            result["country"] = c
        else:
            # maybe US state abbreviation -> country = US
            if parts[1].strip().lower() in _US_STATES:
                result["region"] = parts[1].strip().upper()
                result["country"] = "US"
            else:
                result["region"] = parts[1]
        return result
    # 3+ parts -> city, region, country (last)
    result["city"] = parts[0]
    result["region"] = parts[1]
    result["country"] = normalize_country(parts[-1]) or normalize_country(parts[-2])
    return result


# ---------- Skills ----------
_SKILL_ALIASES = {
    "js": "JavaScript", "javascript": "JavaScript", "java script": "JavaScript",
    "ts": "TypeScript", "typescript": "TypeScript",
    "py": "Python", "python": "Python", "python3": "Python",
    "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js",
    "react": "React", "reactjs": "React", "react.js": "React",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes",
    "tf": "Terraform", "terraform": "Terraform",
    "aws": "AWS", "amazon web services": "AWS",
    "gcp": "GCP", "google cloud": "GCP", "google cloud platform": "GCP",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "ai": "Artificial Intelligence", "artificial intelligence": "Artificial Intelligence",
    "nlp": "NLP", "natural language processing": "NLP",
    "sql": "SQL", "postgres": "PostgreSQL", "postgresql": "PostgreSQL",
    "mongo": "MongoDB", "mongodb": "MongoDB",
    "docker": "Docker", "golang": "Go", "go": "Go",
    "c++": "C++", "cpp": "C++", "c#": "C#",
    "html": "HTML", "css": "CSS",
    "rest": "REST", "graphql": "GraphQL",
    "fastapi": "FastAPI", "django": "Django", "flask": "Flask",
    "pytorch": "PyTorch", "tensorflow": "TensorFlow",
}


def canonicalize_skill(raw: str) -> str:
    if not raw:
        return raw
    s = str(raw).strip().lower()
    if s in _SKILL_ALIASES:
        return _SKILL_ALIASES[s]
    # Title case fallback, preserve already-uppercase short tokens
    return raw.strip()

"""End-to-end pipeline orchestration."""
from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple

from .extractors import (
    detect_and_extract,
    extract_ats_json,
    extract_recruiter_csv,
    extract_recruiter_notes,
    extract_resume_text,
)
from .merger import merge_partials
from .projector import project, validate, ProjectionError
from .schema import DEFAULT_CONFIG


SOURCE_FUNCS = {
    "recruiter_csv": extract_recruiter_csv,
    "ats_json": extract_ats_json,
    "resume": extract_resume_text,
    "notes": extract_recruiter_notes,
}


class Pipeline:
    """Reusable pipeline instance. Stateless for thread safety."""

    def extract(self, sources: Dict[str, Any]) -> List[Tuple[Dict[str, Any], str]]:
        """sources keys may be: recruiter_csv, ats_json, resume, notes, or 'auto:<filename>'."""
        partials: List[Tuple[Dict[str, Any], str]] = []
        for key, content in sources.items():
            if content is None:
                continue
            if key.startswith("auto:"):
                name = key.split(":", 1)[1]
                p, src = detect_and_extract(name, content if isinstance(content, str) else str(content))
                if p:
                    partials.append((p, src))
                continue
            fn = SOURCE_FUNCS.get(key)
            if not fn:
                continue
            try:
                p, src = fn(content)
            except Exception:
                # Robust: a single bad source must not crash the run
                continue
            if p:
                partials.append((p, src))
        return partials

    def merge(self, partials: List[Tuple[Dict[str, Any], str]]) -> Dict[str, Any]:
        return merge_partials(partials)

    def project(self, record: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return project(record, config or DEFAULT_CONFIG)

    def validate(self, out: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> List[str]:
        return validate(out, config or DEFAULT_CONFIG)

    def run(
        self,
        sources: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        partials = self.extract(sources)
        record = self.merge(partials) if partials else self._empty()
        cfg = config or DEFAULT_CONFIG
        try:
            output = self.project(record, cfg)
            errors = self.validate(output, cfg)
        except ProjectionError as e:
            return {
                "ok": False,
                "errors": [str(e)],
                "canonical": record,
                "output": None,
                "sources_used": [src for _, src in partials],
            }
        return {
            "ok": len(errors) == 0,
            "errors": errors,
            "canonical": record,
            "output": output,
            "sources_used": [src for _, src in partials],
        }

    @staticmethod
    def _empty() -> Dict[str, Any]:
        return {
            "candidate_id": "cand_empty",
            "full_name": None,
            "emails": [], "phones": [],
            "location": {"city": None, "region": None, "country": None},
            "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
            "headline": None, "years_experience": None,
            "skills": [], "experience": [], "education": [],
            "provenance": [], "overall_confidence": 0.0,
        }


def run_pipeline(sources: Dict[str, Any], config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return Pipeline().run(sources, config)

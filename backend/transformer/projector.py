"""Projection + validation layer.

Given an internal canonical dict and a runtime config, produce the requested output shape.
"""
from __future__ import annotations
import re
from typing import Any, Dict, List, Optional

from .normalizers import canonicalize_skill, normalize_phone


_INDEX_RE = re.compile(r"^([^\[\]]+)\[(\d+|)\](.*)$")


def _get_path(obj: Any, path: str) -> Any:
    """Read a path like 'emails[0]' or 'skills[].name' from a nested dict.

    skills[].name -> returns list of names.
    """
    if not path:
        return obj
    parts = path.split(".")
    cur: Any = obj
    for raw in parts:
        m = _INDEX_RE.match(raw)
        if m:
            key, idx, rest = m.group(1), m.group(2), m.group(3)
            cur = cur.get(key) if isinstance(cur, dict) else None
            if not isinstance(cur, list):
                return None
            if idx == "":
                # vectorise rest over list
                tail = rest.lstrip(".")
                if not tail:
                    return cur
                return [_get_path(item, tail) for item in cur if isinstance(item, (dict, list))]
            i = int(idx)
            if i >= len(cur):
                return None
            cur = cur[i]
            if rest:
                tail = rest.lstrip(".")
                if tail:
                    cur = _get_path(cur, tail)
        else:
            if isinstance(cur, dict):
                cur = cur.get(raw)
            else:
                return None
        if cur is None:
            return None
    return cur


def _apply_normalize(value: Any, kind: Optional[str]) -> Any:
    if value is None or not kind:
        return value
    if kind == "E164":
        if isinstance(value, list):
            return [normalize_phone(v) for v in value]
        return normalize_phone(value)
    if kind == "canonical":  # skills canonicalisation
        if isinstance(value, list):
            return [
                {**v, "name": canonicalize_skill(v["name"])} if isinstance(v, dict) and "name" in v
                else canonicalize_skill(v) if isinstance(v, str) else v
                for v in value
            ]
        if isinstance(value, str):
            return canonicalize_skill(value)
    return value


def _coerce_type(value: Any, type_hint: Optional[str]) -> Any:
    if value is None or not type_hint:
        return value
    if type_hint == "string":
        return str(value) if not isinstance(value, str) else value
    if type_hint == "number":
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    if type_hint == "string[]":
        if isinstance(value, list):
            return [str(v) for v in value if v is not None]
        return [str(value)]
    if type_hint == "object[]":
        if isinstance(value, list):
            return value
        return [value]
    return value


class ProjectionError(ValueError):
    pass


def project(record: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """Apply the runtime config to project canonical -> output shape."""
    fields = config.get("fields", [])
    on_missing = config.get("on_missing", "null")
    include_prov = config.get("include_provenance", False)
    include_conf = config.get("include_confidence", False)

    out: Dict[str, Any] = {}
    for f in fields:
        out_path = f["path"]
        source_path = f.get("from", out_path)
        value = _get_path(record, source_path)
        value = _apply_normalize(value, f.get("normalize"))
        value = _coerce_type(value, f.get("type"))

        if value is None or (isinstance(value, list) and len(value) == 0):
            required = f.get("required", False)
            if required and on_missing == "error":
                raise ProjectionError(f"Required field missing: {out_path}")
            if on_missing == "omit" and not required:
                continue
            # null fall-through
        out[out_path] = value

    if include_prov:
        out["provenance"] = record.get("provenance", [])
    if include_conf:
        out["overall_confidence"] = record.get("overall_confidence", 0.0)
    return out


def validate(out: Dict[str, Any], config: Dict[str, Any]) -> List[str]:
    """Return a list of validation errors (empty = OK)."""
    errors: List[str] = []
    for f in config.get("fields", []):
        if f.get("required") and out.get(f["path"]) in (None, "", []):
            errors.append(f"Missing required field: {f['path']}")
        # Light type check
        type_hint = f.get("type")
        v = out.get(f["path"])
        if v is None:
            continue
        if type_hint == "string" and not isinstance(v, str):
            errors.append(f"{f['path']} expected string, got {type(v).__name__}")
        if type_hint == "number" and not isinstance(v, (int, float)):
            errors.append(f"{f['path']} expected number")
        if type_hint == "string[]" and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            errors.append(f"{f['path']} expected string[]")
    return errors

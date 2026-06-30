"""CLI: python -m backend.cli --csv path --json path --resume path --notes path [--config cfg.json] [--out out.json]

Examples (from /app):
  cd backend && python -m cli --csv samples/recruiter.csv --json samples/ats.json --resume samples/resume.txt --notes samples/notes.txt
  cd backend && python -m cli --csv samples/recruiter.csv --json samples/ats.json --resume samples/resume.txt --notes samples/notes.txt --config samples/custom_config.json
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

from transformer.pipeline import Pipeline
from transformer.schema import DEFAULT_CONFIG


def _read(p: str | None) -> str | None:
    if not p:
        return None
    path = Path(p)
    if not path.exists():
        print(f"[warn] file not found: {p}", file=sys.stderr)
        return None
    return path.read_text(encoding="utf-8", errors="ignore")


def main() -> int:
    ap = argparse.ArgumentParser(description="Eightfold Multi-Source Candidate Data Transformer")
    ap.add_argument("--csv", help="Recruiter CSV path")
    ap.add_argument("--json", help="ATS JSON path")
    ap.add_argument("--resume", help="Resume .txt path")
    ap.add_argument("--notes", help="Recruiter notes .txt path")
    ap.add_argument("--config", help="Custom projection config JSON path (default: built-in)")
    ap.add_argument("--out", help="Write output JSON here (default: stdout)")
    ap.add_argument("--show-canonical", action="store_true", help="Also print canonical record")
    args = ap.parse_args()

    sources = {
        "recruiter_csv": _read(args.csv),
        "ats_json": _read(args.json),
        "resume": _read(args.resume),
        "notes": _read(args.notes),
    }

    if args.config:
        config = json.loads(Path(args.config).read_text())
    else:
        config = DEFAULT_CONFIG

    result = Pipeline().run(sources, config)

    payload = {
        "ok": result["ok"],
        "errors": result["errors"],
        "sources_used": result["sources_used"],
        "output": result["output"],
    }
    if args.show_canonical:
        payload["canonical"] = result["canonical"]

    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"[ok] wrote {args.out}")
    else:
        print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

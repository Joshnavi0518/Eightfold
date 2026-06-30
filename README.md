# Multi-Source Candidate Data Transformer

**Eightfold Engineering Intern (Jul–Dec 2026) — Assignment**

This project merges candidate data from multiple sources into a single canonical JSON profile. It normalizes fields, resolves conflicts across sources, records provenance, assigns confidence scores, and supports runtime output reshaping via a JSON configuration file.

**Pipeline:** `detect → extract → normalize → merge → confidence → project → validate`

---

## Supported Inputs

| Source | Type | Description |
|--------|------|-------------|
| Recruiter CSV | Structured | Columns: `name`, `email`, `phone`, `current_company`, `title`, `location` |
| ATS JSON | Structured | Semi-structured JSON with non-standard field names (mapped internally) |
| Resume | Unstructured | Plain text (`.txt`) |
| Recruiter notes | Unstructured | Free-form text (`.txt`) |

Sample inputs are provided in `backend/samples/`.

---

## Output

The default output includes: `candidate_id`, `full_name`, `emails`, `phones` (E.164), `location`, `links`, `headline`, `years_experience`, `skills`, `experience`, `education`, `provenance`, and `overall_confidence`.

Pre-generated results on sample inputs:
- `backend/output/default_output.json`
- `backend/output/custom_config_output.json`



---

## Requirements

- Python 3.10 or later
- Node.js 18 or later (for the web UI only)

---

## Setup

```bash
git clone <repository-url>
cd app/backend
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

---

## Run — CLI

All commands below are run from the `backend/` directory.

**Default output (full canonical schema):**

```bash
python cli.py \
  --csv samples/recruiter.csv \
  --json samples/ats.json \
  --resume samples/resume.txt \
  --notes samples/notes.txt
```

**Custom config output:**

```bash
python cli.py \
  --csv samples/recruiter.csv \
  --json samples/ats.json \
  --resume samples/resume.txt \
  --notes samples/notes.txt \
  --config samples/custom_config.json
```

**Write output to a file:**

```bash
python cli.py \
  --csv samples/recruiter.csv \
  --json samples/ats.json \
  --resume samples/resume.txt \
  --notes samples/notes.txt \
  --out output/default_output.json \
  --show-canonical
```

---

## Run — Web UI

**Terminal 1 (API server):**

```bash
cd backend
python -m uvicorn server:app --host 127.0.0.1 --port 8001 --reload
```

**Terminal 2 (frontend):**

```bash
cd frontend
npm install --legacy-peer-deps
npm start
```

Open [http://localhost:3000](http://localhost:3000).

1. Click **Load Samples**
2. Optionally enable **Custom output config**
3. Click **Run Pipeline**
4. Review **Output**, **Canonical**, and **Provenance** tabs

The frontend expects the API at `http://127.0.0.1:8001` (configured in `frontend/.env`).

---

## Tests

```bash
cd backend
python -m pytest tests/ -q
```

---

## Project Structure

```
backend/
  transformer/       # Core pipeline (extract, normalize, merge, project, validate)
  cli.py             # Command-line interface
  server.py          # REST API
  samples/           # Sample input files
  output/            # Pre-generated sample outputs
  tests/             # Test suite
docs/
  Eightfold_Design.pdf
frontend/            # Web UI
```

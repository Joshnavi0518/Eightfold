from fastapi import FastAPI, APIRouter
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

from transformer.pipeline import Pipeline
from transformer.schema import DEFAULT_CONFIG, EXAMPLE_CUSTOM_CONFIG


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

app = FastAPI(title="Multi-Source Candidate Data Transformer")
api_router = APIRouter(prefix="/api")

pipeline = Pipeline()
SAMPLES_DIR = ROOT_DIR / "samples"


# ---------- Models ----------
class TransformRequest(BaseModel):
    recruiter_csv: Optional[str] = None
    ats_json: Optional[str] = None
    resume: Optional[str] = None
    notes: Optional[str] = None
    config: Optional[Dict[str, Any]] = Field(default=None, description="Runtime projection config")


class TransformResponse(BaseModel):
    ok: bool
    errors: List[str]
    sources_used: List[str]
    output: Optional[Dict[str, Any]] = None
    canonical: Optional[Dict[str, Any]] = None


# ---------- Routes ----------
@api_router.get("/")
async def root():
    return {"name": "candidate-transformer", "status": "ok"}


@api_router.get("/config/default")
async def get_default_config():
    return {"default": DEFAULT_CONFIG, "example_custom": EXAMPLE_CUSTOM_CONFIG}


@api_router.get("/samples")
async def get_samples():
    """Return the bundled sample inputs so the UI can prefill."""
    def _read(name: str) -> str:
        p = SAMPLES_DIR / name
        return p.read_text(encoding="utf-8") if p.exists() else ""
    return {
        "recruiter_csv": _read("recruiter.csv"),
        "ats_json": _read("ats.json"),
        "resume": _read("resume.txt"),
        "notes": _read("notes.txt"),
        "custom_config": _read("custom_config.json"),
    }


@api_router.post("/transform", response_model=TransformResponse)
async def transform(req: TransformRequest):
    sources = {
        "recruiter_csv": req.recruiter_csv,
        "ats_json": req.ats_json,
        "resume": req.resume,
        "notes": req.notes,
    }
    result = pipeline.run(sources, req.config or DEFAULT_CONFIG)
    return TransformResponse(**result)


app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

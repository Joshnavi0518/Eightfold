"""Multi-Source Candidate Data Transformer.

Pipeline: detect -> extract -> normalize -> merge -> confidence -> project -> validate
"""
from .pipeline import run_pipeline, Pipeline
from .schema import CanonicalProfile, DEFAULT_CONFIG

__all__ = ["run_pipeline", "Pipeline", "CanonicalProfile", "DEFAULT_CONFIG"]

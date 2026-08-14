"""
DocShield Benchmarks and Accuracy Evaluation Package.
Authored by Rohit.
"""

from .metrics import (
    GroundTruthAnnotation,
    PerformanceMetrics,
    calculate_metrics,
    mask_sensitive_token,
)
from .report_generator import build_markdown_evaluation_report

__all__ = [
    "GroundTruthAnnotation",
    "PerformanceMetrics",
    "calculate_metrics",
    "mask_sensitive_token",
    "build_markdown_evaluation_report",
]

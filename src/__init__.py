"""
DocShield: Enterprise PII Redaction & Document Sanitization System.

Authored by Rohit.

Provides deterministic, format-preserving PII redaction for OpenXML (.docx)
documents, preserving styling, paragraph runs, tables, headers, and media integrity.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from .engine import SanitizationEngine, SanitizationResult

__author__ = "Rohit"
__version__ = "3.2.0"
__all__ = [
    "sanitize_file",
    "SanitizationEngine",
    "SanitizationResult",
    "__author__",
    "__version__",
]


def sanitize_file(
    input_path: Union[str, Path],
    output_path: Union[str, Path],
    engine: Optional[SanitizationEngine] = None,
    **kwargs,
) -> SanitizationResult:
    """
    Sanitize an individual .docx document.

    Args:
        input_path: Path to the source .docx document.
        output_path: Path where the redacted .docx document will be saved.
        engine: Optional pre-warmed SanitizationEngine instance.
        **kwargs: Additional configuration parameters passed to SanitizationEngine.

    Returns:
        SanitizationResult containing statistics and outcome metadata.
    """
    active_engine = engine or SanitizationEngine(**kwargs)
    return active_engine.process(input_path, output_path)

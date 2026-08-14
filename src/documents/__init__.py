"""
DocShield Documents Package.
Authored by Rohit.
"""

from .docx_composer import DocxComposer, RewriteSummary
from .docx_parser import (
    consolidate_document_text,
    extract_field_instructions,
    extract_table_cell_matrix,
    iter_all_paragraphs,
    read_embedded_media,
    read_paragraph_list,
)
from .media_sanitizer import (
    MediaFinding,
    MediaSanitizationOutcome,
    MediaSanitizer,
    create_blank_image_replacement,
)

__all__ = [
    "iter_all_paragraphs",
    "read_paragraph_list",
    "consolidate_document_text",
    "extract_field_instructions",
    "extract_table_cell_matrix",
    "read_embedded_media",
    "DocxComposer",
    "RewriteSummary",
    "MediaSanitizer",
    "MediaFinding",
    "MediaSanitizationOutcome",
    "create_blank_image_replacement",
]

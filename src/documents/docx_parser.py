"""
OpenXML Document Parsing and Extraction Engine.

Authored by Rohit.

Extracts text content, field instructions (e.g. HYPERLINK targets), table structures,
and media parts from Microsoft Word (.docx) ZIP packages.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Iterator, List, Tuple, Union

from lxml import etree

__author__ = "Rohit"
__all__ = [
    "iter_all_paragraphs",
    "read_paragraph_list",
    "consolidate_document_text",
    "extract_field_instructions",
    "extract_table_cell_matrix",
    "read_embedded_media",
]

_WORD_MAIN_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_TEXT_CONTAINER_PARTS = re.compile(
    r"^word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$"
)


def _qname(tag_suffix: str) -> str:
    """Format an OpenXML tag name with the standard WordprocessingML namespace."""
    return f"{{{_WORD_MAIN_NS}}}{tag_suffix}"


def iter_all_paragraphs(docx_filepath: Union[str, Path]) -> Iterator[Tuple[str, str]]:
    """
    Stream (part_name, paragraph_text) for every w:p element across the entire .docx package.
    Extracts text from both w:t and w:delText (tracked changes) nodes.
    """
    with zipfile.ZipFile(Path(docx_filepath)) as docx_zip:
        for entry_name in docx_zip.namelist():
            if not _TEXT_CONTAINER_PARTS.match(entry_name):
                continue
            xml_tree = etree.fromstring(docx_zip.read(entry_name))
            for p_node in xml_tree.iter(_qname("p")):
                extracted_text = "".join(
                    text_node.text or ""
                    for text_node in p_node.iter(_qname("t"), _qname("delText"))
                )
                if extracted_text.strip():
                    yield entry_name, extracted_text


def read_paragraph_list(docx_filepath: Union[str, Path]) -> List[str]:
    """Retrieve an ordered list of all non-blank paragraphs in the document package."""
    return [text_val for _, text_val in iter_all_paragraphs(docx_filepath)]


def consolidate_document_text(paragraph_collection: List[str]) -> str:
    """Join paragraph strings with newline separators for entity analysis."""
    return "\n".join(paragraph_collection)


def extract_field_instructions(docx_filepath: Union[str, Path]) -> List[str]:
    """
    Extract all raw field code instructions (w:instrText) across the document.
    Ensures hidden HYPERLINK mailto and web targets are inspected for PII.
    """
    field_codes: List[str] = []
    with zipfile.ZipFile(Path(docx_filepath)) as docx_zip:
        for entry_name in docx_zip.namelist():
            if not _TEXT_CONTAINER_PARTS.match(entry_name):
                continue
            xml_tree = etree.fromstring(docx_zip.read(entry_name))
            for instr_node in xml_tree.iter(_qname("instrText")):
                if instr_node.text and instr_node.text.strip():
                    field_codes.append(instr_node.text.strip())
    return field_codes


def extract_table_cell_matrix(docx_filepath: Union[str, Path]) -> Iterator[List[str]]:
    """
    Stream table rows as lists of cell text strings.
    Essential for parsing two-column glossary tables (Term | Description).
    """
    with zipfile.ZipFile(Path(docx_filepath)) as docx_zip:
        for entry_name in docx_zip.namelist():
            if not _TEXT_CONTAINER_PARTS.match(entry_name):
                continue
            xml_tree = etree.fromstring(docx_zip.read(entry_name))
            for row_node in xml_tree.iter(_qname("tr")):
                cell_texts: List[str] = []
                for cell_node in row_node.iterfind(_qname("tc")):
                    cell_content = "".join(
                        t_node.text or ""
                        for t_node in cell_node.iter(_qname("t"), _qname("delText"))
                    )
                    cell_texts.append(" ".join(cell_content.split()))
                if any(cell_texts):
                    yield cell_texts


def read_embedded_media(docx_filepath: Union[str, Path]) -> List[Tuple[str, bytes]]:
    """Extract all embedded image files from word/media/ as (filename, raw_bytes)."""
    with zipfile.ZipFile(Path(docx_filepath)) as docx_zip:
        return [
            (entry_name, docx_zip.read(entry_name))
            for entry_name in docx_zip.namelist()
            if entry_name.startswith("word/media/")
        ]

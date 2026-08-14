"""
Integration Test Suite: End-to-End Sanitization Engine & Boundary Edge Cases.

Authored by Rohit.
"""

from __future__ import annotations

import zipfile
import pytest
from docx import Document

from src.documents.docx_parser import read_paragraph_list
from src.engine import SanitizationEngine


@pytest.fixture(scope="module")
def engine():
    """Shared SanitizationEngine instance without media scanning for fast testing."""
    return SanitizationEngine(redact_images=False)


def generate_test_docx(filepath, paragraphs, table_matrix=None):
    doc = Document()
    for text_line in paragraphs:
        doc.add_paragraph(text_line)
    if table_matrix:
        tbl = doc.add_table(rows=0, cols=2)
        for col1, col2 in table_matrix:
            row_cells = tbl.add_row().cells
            row_cells[0].text = col1
            row_cells[1].text = col2
    doc.save(filepath)
    return filepath


class TestEndToEndSanitization:
    """Verifies end-to-end sanitization on realistic synthetic document excerpts."""

    def test_pii_entities_sanitized_and_document_valid(self, engine, tmp_path):
        src_path = generate_test_docx(
            tmp_path / "source.docx",
            [
                "Contact Person: Devendra Kulkarni, Company Secretary.",
                "Email: devendra.kulkarni@example-corp.com, Telephone: +91 98765 43210.",
                "Registered Office: 14, Sunrise Towers, Baner Road, Pune - 411045, India.",
                "His Aadhaar number is 3141 5926 5351 and PAN is ABCPD1234E.",
            ],
        )
        out_path = tmp_path / "sanitized.docx"
        outcome = engine.process(src_path, out_path)

        output_paragraphs = read_paragraph_list(out_path)
        combined_text = "\n".join(output_paragraphs)

        for sensitive_item in (
            "Devendra Kulkarni",
            "devendra.kulkarni@example-corp.com",
            "98765 43210",
            "3141 5926 5351",
            "ABCPD1234E",
        ):
            assert sensitive_item not in combined_text, f"{sensitive_item} survived sanitization"

        assert outcome.total_replacements > 0
        assert Document(out_path).paragraphs, "Output document must remain a readable Word file."

    def test_table_and_package_geometry_preserved(self, engine, tmp_path):
        src_path = generate_test_docx(
            tmp_path / "table_doc.docx",
            ["Authored by Charulata Bhagat."],
            table_matrix=[("Term", "Description"), ("ASBA", "Application blocked amount")],
        )
        out_path = tmp_path / "table_out.docx"
        engine.process(src_path, out_path)

        with zipfile.ZipFile(src_path) as z_a, zipfile.ZipFile(out_path) as z_b:
            assert z_a.namelist() == z_b.namelist()
        assert len(Document(out_path).tables) == 1

    def test_consistent_surrogate_across_multiple_mentions(self, engine, tmp_path):
        src_path = generate_test_docx(
            tmp_path / "repeats.docx",
            [
                "Farhan Inamdar is the designated director.",
                "The board confirmed Farhan Inamdar for another term.",
                "All filings were executed by Farhan Inamdar today.",
            ],
        )
        out_path = tmp_path / "repeats_out.docx"
        outcome = engine.process(src_path, out_path)

        combined_text = "\n".join(read_paragraph_list(out_path))
        assert "Farhan Inamdar" not in combined_text
        surrogate = outcome.mapping.get("farhan inamdar")
        if surrogate:
            assert combined_text.count(surrogate) == 3


class TestBoundaryAndEdgeCaseDocuments:
    """Verifies that awkward or empty document structures never trigger unhandled exceptions."""

    def test_empty_document(self, engine, tmp_path):
        src = generate_test_docx(tmp_path / "empty.docx", [])
        out = tmp_path / "empty_out.docx"
        outcome = engine.process(src, out)
        assert out.exists()
        assert outcome.total_replacements == 0

    def test_clean_document_without_pii(self, engine, tmp_path):
        src = generate_test_docx(tmp_path / "clean.docx", [
            "This section outlines standard manufacturing procedures.",
            "Fiscal output increased by twelve percent over the quarter.",
        ])
        out = tmp_path / "clean_out.docx"
        outcome = engine.process(src, out)
        assert out.exists()
        assert read_paragraph_list(src) == read_paragraph_list(out)
        assert outcome.total_replacements == 0

    def test_document_lacking_glossary(self, engine, tmp_path):
        src = generate_test_docx(tmp_path / "no_glossary.docx", [
            "Contact Gauri Hublikar at gauri@example.com directly.",
        ])
        out = tmp_path / "no_glossary_out.docx"
        outcome = engine.process(src, out)
        assert outcome.defined_terms_learned == 0
        assert "gauri@example.com" not in "\n".join(read_paragraph_list(out))

    def test_document_with_whitespace_paragraphs(self, engine, tmp_path):
        src = generate_test_docx(tmp_path / "spaces.docx", ["   ", "\t\t", ""])
        out = tmp_path / "spaces_out.docx"
        outcome = engine.process(src, out)
        assert out.exists()

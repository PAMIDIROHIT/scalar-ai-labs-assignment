"""
Unit Test Suite: OpenXML Document Composer and Fragmented Run Rewriting.

Authored by Rohit.
"""

import zipfile
import pytest
from docx import Document

from src.documents.docx_composer import DocxComposer
from src.sanitizers.stream_matcher import TokenStreamMatcher


@pytest.fixture
def split_run_docx(tmp_path):
    """Generate a test docx where an entity spans multiple w:r formatting runs."""
    doc_path = tmp_path / "fragmented.docx"
    doc = Document()
    p = doc.add_paragraph()
    for text_fragment, is_bold in [
        ("The promoter ", False),
        ("Everest", True),
        (" ", True),
        ("Family", True),
        (" ", True),
        ("Trust", True),
        (" holds majority equity.", False),
    ]:
        r = p.add_run(text_fragment)
        r.bold = is_bold
    doc.save(doc_path)
    return doc_path


class TestDocxComposer:
    """Verifies that in-place OpenXML rewriting preserves structure and formatting."""

    def test_entity_spanning_runs_replaced_once(self, split_run_docx, tmp_path):
        out_path = tmp_path / "sanitized.docx"
        composer = DocxComposer({"everest family trust": "Acme Holdings Limited"})
        stats = composer.compose(split_run_docx, out_path)

        text_content = "\n".join(p.text for p in Document(out_path).paragraphs)
        assert "Everest Family Trust" not in text_content
        assert text_content.count("Acme Holdings Limited") == 1
        assert stats.total == 1

    def test_formatting_on_adjacent_runs_preserved(self, split_run_docx, tmp_path):
        out_path = tmp_path / "sanitized.docx"
        DocxComposer({"everest family trust": "Acme Holdings Limited"}).compose(split_run_docx, out_path)

        first_p = Document(out_path).paragraphs[0]
        assert first_p.runs[0].text == "The promoter "
        assert not first_p.runs[0].bold
        assert first_p.runs[-1].text == " holds majority equity."

    def test_longest_matching_entity_precedence(self, tmp_path):
        src_path, out_path = tmp_path / "in.docx", tmp_path / "out.docx"
        doc = Document()
        doc.add_paragraph("Example Cables Limited and Example Cables Private Limited")
        doc.save(src_path)

        DocxComposer({
            "example cables": "SHORT_CORP",
            "example cables limited": "Paramount Limited",
        }).compose(src_path, out_path)

        result_text = Document(out_path).paragraphs[0].text
        assert "Paramount Limited" in result_text
        assert "SHORT_CORP Limited" not in result_text

    def test_hyperlink_field_instructions_rewritten(self, tmp_path):
        src_path, out_path = tmp_path / "hyperlink.docx", tmp_path / "sanitized_hyperlink.docx"
        doc = Document()
        doc.add_paragraph("Support channel")
        doc.save(src_path)

        # Inject hidden instrText hyperlink
        with zipfile.ZipFile(src_path) as z_in:
            payloads = {n: z_in.read(n) for n in z_in.namelist()}
        doc_xml = payloads["word/document.xml"].decode("utf-8")
        doc_xml = doc_xml.replace(
            "</w:body>",
            '<w:p><w:r><w:instrText xml:space="preserve"> HYPERLINK '
            '"mailto:director@secret-firm.com" </w:instrText></w:r></w:p></w:body>',
        )
        payloads["word/document.xml"] = doc_xml.encode("utf-8")

        with zipfile.ZipFile(src_path, "w") as z_out:
            for name, data in payloads.items():
                z_out.writestr(name, data)

        DocxComposer({"director@secret-firm.com": "contact@example.com"}).compose(src_path, out_path)

        with zipfile.ZipFile(out_path) as z_res:
            res_xml = z_res.read("word/document.xml").decode("utf-8")
        assert "director@secret-firm.com" not in res_xml
        assert "contact@example.com" in res_xml

    def test_package_file_entries_remain_identical(self, split_run_docx, tmp_path):
        out_path = tmp_path / "out.docx"
        DocxComposer({"everest family trust": "Acme Holdings Limited"}).compose(split_run_docx, out_path)
        with zipfile.ZipFile(split_run_docx) as z_a, zipfile.ZipFile(out_path) as z_b:
            assert z_a.namelist() == z_b.namelist()


class TestTokenStreamMatcher:
    """Verifies token boundary rules and regex transformations."""

    def test_partial_match_inside_email_prefix_suppressed(self):
        matcher = TokenStreamMatcher({"ksh": "Acme"})
        text, count = matcher.transform("inquiries sent to ksh@corp.portal.example.com")
        assert count == 0
        assert "ksh@corp.portal.example.com" in text

    def test_whole_email_address_is_replaced(self):
        matcher = TokenStreamMatcher({"ksh@corp.portal.example.com": "support@example.com"})
        text, count = matcher.transform("inquiries sent to ksh@corp.portal.example.com")
        assert count == 1
        assert "support@example.com" in text

    def test_word_boundary_isolation(self):
        matcher = TokenStreamMatcher({"us": "THEM"})
        text, count = matcher.transform("focus on customer focus")
        assert count == 0
        assert text == "focus on customer focus"

    def test_matches_across_multiline_breaks(self):
        matcher = TokenStreamMatcher({"acme holdings": "Nexus Corporation"})
        text, count = matcher.transform("affiliate of Acme\nHoldings incorporated")
        assert count == 1
        assert "Nexus Corporation" in text

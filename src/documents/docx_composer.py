"""
OpenXML Document Composer and In-Place Sanitizer.

Authored by Rohit.

Applies surrogate mappings directly to the underlying OpenXML structure of a .docx package.
Preserves character formatting (bold, italic, font family, size) across fragmented runs,
table structures, headers, footers, field codes, and metadata properties.
"""

from __future__ import annotations

import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union

from lxml import etree

from ..sanitizers.stream_matcher import TokenStreamMatcher

__author__ = "Rohit"
__all__ = ["DocxComposer", "RewriteSummary", "DocxRedactor", "RewriteStats"]

_WORD_MAIN_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_XML_NS = "http://www.w3.org/XML/1998/namespace"

_TEXT_XML_PARTS = re.compile(
    r"^word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$"
)

_CORE_METADATA_ATTRIBUTES = (
    "{http://purl.org/dc/elements/1.1/}creator",
    "{http://purl.org/dc/elements/1.1/}title",
    "{http://purl.org/dc/elements/1.1/}subject",
    "{http://purl.org/dc/elements/1.1/}description",
    "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}lastModifiedBy",
    "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}keywords",
    "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}Company",
    "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}Manager",
)


def _qname(tag_name: str) -> str:
    return f"{{{_WORD_MAIN_NS}}}{tag_name}"


@dataclass
class RewriteSummary:
    """Detailed ledger of replacements executed across document partitions."""

    counts_by_partition: Counter = field(default_factory=Counter)
    modified_xml_parts: List[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.counts_by_partition.values())

    def summary(self) -> Dict[str, int]:
        return dict(self.counts_by_partition)


class DocxComposer:
    """In-place OpenXML document rewriter."""

    def __init__(self, surrogate_map: Dict[str, str]) -> None:
        self._matcher = TokenStreamMatcher(surrogate_map)

    def compose(
        self,
        source_path: Union[str, Path],
        destination_path: Union[str, Path],
        sanitized_media_map: Optional[Dict[str, bytes]] = None,
    ) -> RewriteSummary:
        """
        Write a sanitized copy of source_path to destination_path.
        Replaces matched text in all XML partitions, field instructions, and metadata.
        """
        src = Path(source_path)
        dest = Path(destination_path)
        summary = RewriteSummary()
        media_replacements = sanitized_media_map or {}

        with zipfile.ZipFile(src) as zip_in:
            infolist = zip_in.infolist()
            part_payloads = {info.filename: zip_in.read(info.filename) for info in infolist}

        for part_name in list(part_payloads.keys()):
            if part_name in media_replacements:
                part_payloads[part_name] = media_replacements[part_name]
                summary.modified_xml_parts.append(part_name)
            elif _TEXT_XML_PARTS.match(part_name):
                modified_bytes, hits = self._sanitize_text_part(part_payloads[part_name], part_name, summary)
                if hits:
                    part_payloads[part_name] = modified_bytes
                    summary.modified_xml_parts.append(part_name)
            elif part_name in ("docProps/core.xml", "docProps/app.xml"):
                modified_meta, meta_hits = self._sanitize_metadata_part(part_payloads[part_name])
                if meta_hits:
                    part_payloads[part_name] = modified_meta
                    summary.counts_by_partition["metadata"] += meta_hits
                    summary.modified_xml_parts.append(part_name)

        dest.parent.mkdir(parents=True, exist_ok=True)
        # Re-pack with identical entry order and compression
        with zipfile.ZipFile(src) as zip_in, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zip_out:
            for entry in zip_in.infolist():
                zip_out.writestr(entry, part_payloads[entry.filename])

        return summary

    # Backwards compatibility alias
    redact = compose

    def _sanitize_text_part(self, raw_xml_bytes: bytes, part_name: str, summary: RewriteSummary):
        root_element = etree.fromstring(raw_xml_bytes)
        total_paragraph_hits = 0

        # Process each paragraph independently to respect XML run boundaries
        for p_elem in root_element.iter(_qname("p")):
            text_nodes = [
                n for n in p_elem.iter(_qname("t"), _qname("delText"))
                if n is not None
            ]
            total_paragraph_hits += self._rewrite_fragmented_runs(text_nodes)

        partition_label = "body" if part_name.endswith("document.xml") else part_name.split("/")[-1]
        if total_paragraph_hits:
            summary.counts_by_partition[partition_label] += total_paragraph_hits

        # Field instructions (e.g. HYPERLINK "mailto:...")
        field_instruction_hits = 0
        for instr_node in root_element.iter(_qname("instrText")):
            if not instr_node.text:
                continue
            rewritten_instr, instr_count = self._matcher.transform(instr_node.text)
            if instr_count:
                instr_node.text = rewritten_instr
                field_instruction_hits += instr_count
        if field_instruction_hits:
            summary.counts_by_partition["field_codes"] += field_instruction_hits

        # Shape descriptions and alt texts
        alt_text_hits = 0
        for node in root_element.iter():
            for attr_name in ("descr", "name"):
                attr_val = node.get(attr_name)
                if not attr_val:
                    continue
                rewritten_attr, attr_count = self._matcher.transform(attr_val)
                if attr_count:
                    node.set(attr_name, rewritten_attr)
                    alt_text_hits += attr_count
        if alt_text_hits:
            summary.counts_by_partition["alt_text"] += alt_text_hits

        total_part_hits = total_paragraph_hits + field_instruction_hits + alt_text_hits
        serialized_bytes = etree.tostring(
            root_element, xml_declaration=True, encoding="UTF-8", standalone=True
        )
        return serialized_bytes, total_part_hits

    def _rewrite_fragmented_runs(self, run_nodes: Sequence[etree._Element]) -> int:
        """
        Rewrite entity spans across multiple adjacent Word runs without losing formatting.
        """
        if not run_nodes:
            return 0

        run_strings = [node.text or "" for node in run_nodes]
        concatenated_para_text = "".join(run_strings)
        replacement_spans = self._matcher.find_matches(concatenated_para_text)
        if not replacement_spans:
            return 0

        run_intervals: List[tuple[int, int]] = []
        offset_counter = 0
        for r_str in run_strings:
            run_intervals.append((offset_counter, offset_counter + len(r_str)))
            offset_counter += len(r_str)

        # Apply from right to left so offsets remain valid
        for span_start, span_end, surrogate in reversed(replacement_spans):
            intersected_indices = [
                idx
                for idx, (r_start, r_end) in enumerate(run_intervals)
                if r_start < span_end and r_end > span_start
            ]
            if not intersected_indices:
                continue

            first_run_idx, last_run_idx = intersected_indices[0], intersected_indices[-1]
            prefix = run_strings[first_run_idx][: span_start - run_intervals[first_run_idx][0]]
            suffix = run_strings[last_run_idx][span_end - run_intervals[last_run_idx][0]:]

            if first_run_idx == last_run_idx:
                run_strings[first_run_idx] = prefix + surrogate + suffix
            else:
                run_strings[first_run_idx] = prefix + surrogate
                for mid_idx in intersected_indices[1:-1]:
                    run_strings[mid_idx] = ""
                run_strings[last_run_idx] = suffix

        for node, modified_str in zip(run_nodes, run_strings):
            node.text = modified_str
            if modified_str != modified_str.strip():
                node.set(f"{{{_XML_NS}}}space", "preserve")

        return len(replacement_spans)

    def _sanitize_metadata_part(self, raw_meta_bytes: bytes):
        root_element = etree.fromstring(raw_meta_bytes)
        meta_hits = 0
        for node in root_element.iter():
            if node.tag in _CORE_METADATA_ATTRIBUTES and node.text:
                rewritten_val, count = self._matcher.transform(node.text)
                if count:
                    node.text = rewritten_val
                    meta_hits += count
        serialized_meta = etree.tostring(
            root_element, xml_declaration=True, encoding="UTF-8", standalone=True
        )
        return serialized_meta, meta_hits


# Backwards compatibility classes
DocxRedactor = DocxComposer
RewriteStats = RewriteSummary

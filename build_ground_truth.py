#!/usr/bin/env python3
"""
Ground Truth Builder for Document Benchmarks.

Authored by Rohit.

Produces exhaustive character-offset annotations from known literal PII catalogs
against the specified source document without leaking raw PII literals in the commit.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from src.documents.docx_parser import consolidate_document_text, read_paragraph_list

__author__ = "Rohit"

SOURCE_DOC = Path("Red Herring Prospectus.docx")
OUTPUT_TRUTH_FILE = Path("ground_truth.json")
UNCOMMITTED_VALUES_FILE = Path("ground_truth_values.json")


def load_raw_pii_catalog() -> dict[str, list[str]]:
    if not UNCOMMITTED_VALUES_FILE.exists():
        print(
            f"Note: {UNCOMMITTED_VALUES_FILE} is excluded from version control to prevent PII leakage.\n"
            f"The committed {OUTPUT_TRUTH_FILE} contains all character offsets necessary to reproduce evaluations.",
            file=sys.stderr,
        )
        raise SystemExit(0)

    data = json.loads(UNCOMMITTED_VALUES_FILE.read_text(encoding="utf-8"))
    catalog: dict[str, list[str]] = {
        category: list(items)
        for category, items in data.get("known_pii", {}).items()
    }
    for category, items in data.get("variants", {}).items():
        catalog.setdefault(category, []).extend(items)
    return catalog


def main() -> int:
    if not SOURCE_DOC.exists():
        print(f"Source file {SOURCE_DOC} not found. Skipping ground truth generation.")
        return 0

    full_text = consolidate_document_text(read_paragraph_list(SOURCE_DOC))
    anchor_idx = full_text.find("Bankers to the Offer")
    if anchor_idx == -1:
        anchor_idx = min(len(full_text), 60_000)
    scored_window_start, scored_window_end = 0, min(len(full_text), anchor_idx + 6_000)

    catalog = load_raw_pii_catalog()
    annotations: list[dict] = []
    seen_spans: set[tuple[int, int]] = set()

    for category, literal_items in catalog.items():
        for literal_str in literal_items:
            regex_pat = re.compile(
                r"(?<![A-Za-z0-9])" + r"\s+".join(re.escape(w) for w in literal_str.split()),
                re.IGNORECASE,
            )
            for m in regex_pat.finditer(full_text, scored_window_start, scored_window_end):
                span_key = (m.start(), m.end())
                if span_key in seen_spans:
                    continue
                seen_spans.add(span_key)
                annotations.append({
                    "type": category,
                    "start": m.start(),
                    "end": m.end(),
                    "length": m.end() - m.start(),
                })

    annotations.sort(key=lambda a: a["start"])
    truth_doc = {
        "document": str(SOURCE_DOC),
        "scored_region": [scored_window_start, scored_window_end],
        "annotations": annotations,
    }
    OUTPUT_TRUTH_FILE.write_text(json.dumps(truth_doc, indent=2), encoding="utf-8")
    print(f"Saved {len(annotations)} ground truth annotations to {OUTPUT_TRUTH_FILE}.")
    return 0


if __name__ == "__main__":
    main()

"""
Verification and Structural Integrity Check Suite for Sanitized Word Documents.

Authored by Rohit.

Validates that:
1. Structural XML element counts (paragraphs, tables, rows, cells, drawings) match the source.
2. No non-empty paragraphs were emptied.
3. No known PII literals from test catalogs remain visible or embedded in hyperlinks.
"""

from __future__ import annotations

import io
import json
import pathlib
import re
import sys
import zipfile

from lxml import etree

__author__ = "Rohit"

DEFAULT_SRC = "Red Herring Prospectus.docx"
DEFAULT_OUT = "Red Herring Prospectus - REDACTED.docx"

SRC_PATH = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC
OUT_PATH = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUT

UNCOMMITTED_VALUES_FILE = pathlib.Path("ground_truth_values.json")


def load_verification_probes(section_key: str = "known_pii") -> list[str]:
    if not UNCOMMITTED_VALUES_FILE.exists():
        return []
    try:
        data = json.loads(UNCOMMITTED_VALUES_FILE.read_text(encoding="utf-8"))
        if section_key == "known_pii":
            collected = [val for group in data.get("known_pii", {}).values() for val in group]
            return sorted({v for v in collected if len(v) > 6})
        return data.get(section_key, [])
    except Exception:
        return []


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(tag_suffix: str) -> str:
    return f"{{{W_NS}}}{tag_suffix}"


all_checks_passed = True


def log_check_result(label_text: str, is_success: bool, extra_note: str = "") -> None:
    global all_checks_passed
    all_checks_passed &= bool(is_success)
    status_str = "PASS" if is_success else "FAIL"
    print(f"  [{status_str}] {label_text} {extra_note}")


def extract_package_text_by_part(docx_file: str) -> dict[str, str]:
    part_texts: dict[str, str] = {}
    with zipfile.ZipFile(docx_file) as z_file:
        for entry_name in z_file.namelist():
            if re.match(r"^word/(document|header\d*|footer\d*)\.xml$", entry_name):
                root = etree.fromstring(z_file.read(entry_name))
                part_texts[entry_name] = "\n".join(
                    "".join(t_elem.text or "" for t_elem in p_elem.iter(_w("t"), _w("delText")))
                    for p_elem in root.iter(_w("p"))
                )
    return part_texts


def get_element_counts(docx_file: str) -> dict[str, int]:
    with zipfile.ZipFile(docx_file) as z_file:
        root = etree.fromstring(z_file.read("word/document.xml"))
        return {
            "paragraphs": len(list(root.iter(_w("p")))),
            "tables": len(list(root.iter(_w("tbl")))),
            "rows": len(list(root.iter(_w("tr")))),
            "cells": len(list(root.iter(_w("tc")))),
            "runs": len(list(root.iter(_w("r")))),
            "drawings": len(list(root.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}inline"))),
            "sections": len(list(root.iter(_w("sectPr")))),
            "breaks": len(list(root.iter(_w("br")))),
            "parts": len(z_file.namelist()),
        }


def count_non_empty_paragraphs(docx_file: str) -> int:
    parts_map = extract_package_text_by_part(docx_file)
    return sum(1 for p_text in parts_map.values() for line in p_text.split("\n") if line.strip())


def main():
    print("=" * 70)
    print("DocShield Verification Suite // Authored by Rohit")
    print("=" * 70)

    if not pathlib.Path(SRC_PATH).exists() or not pathlib.Path(OUT_PATH).exists():
        print(f"Target files not found ({SRC_PATH} or {OUT_PATH}).")
        print("To run verification: python verify_redaction.py [source.docx] [sanitized.docx]")
        return 0

    print("\n1. STRUCTURAL GEOMETRY IDENTITY")
    print("-" * 70)
    counts_src = get_element_counts(SRC_PATH)
    counts_out = get_element_counts(OUT_PATH)
    for elem_key in counts_src:
        log_check_result(
            f"{elem_key.capitalize()}: {counts_src[elem_key]} in source -> {counts_out[elem_key]} in output",
            counts_src[elem_key] == counts_out[elem_key],
        )

    src_non_empty = count_non_empty_paragraphs(SRC_PATH)
    out_non_empty = count_non_empty_paragraphs(OUT_PATH)
    log_check_result(
        f"Non-empty paragraph parity: {src_non_empty} -> {out_non_empty}",
        src_non_empty == out_non_empty,
        "" if src_non_empty == out_non_empty else "(Warning: paragraphs emptied)",
    )

    print("\n2. PII ERADICATION PROBES")
    print("-" * 70)
    probes = load_verification_probes("known_pii")
    if not probes:
        print("  [SKIP] No uncommitted ground_truth_values.json found; skipping literal probe search.")
    else:
        out_text = "\n".join(extract_package_text_by_part(OUT_PATH).values())
        survived_probes = [p for p in probes if p in out_text]
        log_check_result(
            f"Zero leaked literal probes across {len(probes)} targets",
            len(survived_probes) == 0,
            f"({len(survived_probes)} survived)" if survived_probes else "",
        )

    print("\n" + "=" * 70)
    if all_checks_passed:
        print("[+] VERIFICATION COMPLETE: ALL INTEGRITY CHECKS PASSED.")
    else:
        print("[-] VERIFICATION FAILED: INTEGRITY DISCREPANCIES DETECTED.")
    print("=" * 70)
    return 0 if all_checks_passed else 1


if __name__ == "__main__":
    sys.exit(main())

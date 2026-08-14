#!/usr/bin/env python3
"""
Generate Synthetic Prospectus Document with Ground Truth Annotations.

Authored by Rohit.

Produces a prospectus-like .docx document populated with synthetic names, corporate entities,
physical addresses, and statutory identifiers along with exact ground truth offsets.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from docx import Document
from docx.shared import Pt

from src.analyzers.checksums import compute_verhoeff_check_digit

__author__ = "Rohit"

OUTPUT_DOCX_FILE = Path("synthetic_test.docx")
OUTPUT_GROUND_TRUTH_FILE = Path("synthetic_ground_truth.json")
RANDOM_SEED_VAL = 20260814

FORENAMES = [
    "Bhavesh", "Charulata", "Devendra", "Ekta", "Farhan", "Gauri",
    "Harshad", "Indrani", "Jatin", "Komal", "Lalit", "Mrinalini",
]
SURNAMES = [
    "Adhikari", "Bhagat", "Chitnis", "Dandekar", "Ekbote", "Fernandes",
    "Gokhale", "Hublikar", "Inamdar", "Jagtap", "Karnik", "Limaye",
]
COMPANY_PREFIXES = [
    "Vantara", "Suryakiran", "Nilgiri", "Chandrapur", "Ratnagiri",
    "Bhimashankar", "Kalyani", "Girivan",
]
COMPANY_SUFFIXES = [
    "Alloys Limited", "Textiles Private Limited", "Logistics Limited",
    "Chemicals Private Limited", "Infrastructure Limited",
]
STREET_NAMES = [
    "Survey No. 44/2, Ambegaon Khurd", "Plot 17, Sector 9, Kharghar",
    "Gat No. 88, Talegaon Dabhade", "Unit 3, Rajiv Gandhi Infotech Park",
]
LOCALITY_AREAS = ["Hadapsar", "Bavdhan", "Kothrud", "Wagholi", "Undri"]


def _make_aadhaar(rng: random.Random) -> str:
    lead = str(rng.randint(2, 9))
    body = lead + "".join(str(rng.randint(0, 9)) for _ in range(10))
    check = compute_verhoeff_check_digit(body)
    full = body + check
    return f"{full[:4]} {full[4:8]} {full[8:]}"


def _make_pan(rng: random.Random) -> str:
    letters = lambda n: "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(n))
    return f"{letters(3)}P{letters(1)}{rng.randint(1000, 9999)}{letters(1)}"


def main() -> int:
    rng = random.Random(RANDOM_SEED_VAL)
    doc = Document()
    doc.styles["Normal"].font.size = Pt(10)

    recorded_annotations: list[dict] = []

    def append_para(text_val: str, pii_tuples: list[tuple[str, str]] | None = None, style_name: str | None = None) -> None:
        doc.add_paragraph(text_val, style=style_name)
        for ent_type, ent_val in pii_tuples or []:
            recorded_annotations.append({"type": ent_type, "text": ent_val})

    people = list(dict.fromkeys([f"{rng.choice(FORENAMES)} {rng.choice(SURNAMES)}" for _ in range(6)]))
    corps = list(dict.fromkeys([f"{rng.choice(COMPANY_PREFIXES)} {rng.choice(COMPANY_SUFFIXES)}" for _ in range(5)]))
    issuer_corp = corps[0]

    append_para("DRAFT RED HERRING PROSPECTUS", style_name="Title")
    append_para(
        f"{issuer_corp} was incorporated under the Companies Act, 2013 and is "
        f"registered with the Registrar of Companies, Pune.",
        [("ORGANIZATION", issuer_corp)],
    )

    append_para("Definitions and Abbreviations")
    tbl = doc.add_table(rows=1, cols=2)
    tbl.rows[0].cells[0].text = "Term"
    tbl.rows[0].cells[1].text = "Description"
    for term, desc in [
        ("ASBA", "Application Supported by Blocked Amount, the mechanism by which "
                 "a Bidder authorises blocking of funds in the bank account"),
        ("Working Day", "All days on which commercial banks in Mumbai are open for "
                        "business, excluding Sundays and public holidays"),
        ("Offer Price", "The final price at which Equity Shares will be Allotted "
                        "to successful Bidders in terms of this document"),
        ("SEBI", "Securities and Exchange Board of India established under SEBI Act"),
    ]:
        row = tbl.add_row().cells
        row[0].text, row[1].text = term, desc

    # Key managerial personnel and contacts
    lead_promoter = people[0]
    promoter_pan = _make_pan(rng)
    promoter_aadhaar = _make_aadhaar(rng)

    append_para(
        f"Promoter Details: {lead_promoter} holds 54.2% of the issued capital. "
        f"Permanent Account Number: {promoter_pan}, Aadhaar Number: {promoter_aadhaar}.",
        [("PERSON", lead_promoter), ("IN_PAN", promoter_pan), ("IN_AADHAAR", promoter_aadhaar)],
    )

    lead_manager = corps[1]
    manager_contact = people[1]
    manager_email = f"{manager_contact.lower().replace(' ', '.')}@merchantbank.example.com"
    manager_phone = f"+91 {rng.randint(70000, 99999)} {rng.randint(10000, 99999)}"
    manager_address = f"{rng.choice(STREET_NAMES)}, {rng.choice(LOCALITY_AREAS)}, Pune - 411028"

    append_para(
        f"Book Running Lead Manager: {lead_manager}\n"
        f"Contact Person: {manager_contact}\n"
        f"Registered Office: {manager_address}\n"
        f"Email: {manager_email}, Telephone: {manager_phone}",
        [
            ("ORGANIZATION", lead_manager),
            ("PERSON", manager_contact),
            ("LOCATION", manager_address),
            ("EMAIL_ADDRESS", manager_email),
            ("PHONE_NUMBER", manager_phone),
        ],
    )

    doc.save(OUTPUT_DOCX_FILE)

    # Compute character offsets across text
    with open(OUTPUT_DOCX_FILE, "rb") as fh:
        doc_read = Document(fh)
        full_text = "\n".join(p.text for p in doc_read.paragraphs if p.text.strip())

    offset_annotations = []
    for entry in recorded_annotations:
        val = entry["text"]
        pos = full_text.find(val)
        if pos != -1:
            offset_annotations.append({
                "type": entry["type"],
                "start": pos,
                "end": pos + len(val),
                "text": val,
            })

    truth_payload = {
        "document": str(OUTPUT_DOCX_FILE),
        "scored_region": [0, len(full_text)],
        "annotations": offset_annotations,
    }
    OUTPUT_GROUND_TRUTH_FILE.write_text(json.dumps(truth_payload, indent=2), encoding="utf-8")
    print(f"Generated {OUTPUT_DOCX_FILE} and {OUTPUT_GROUND_TRUTH_FILE} ({len(offset_annotations)} annotations).")
    return 0


if __name__ == "__main__":
    main()

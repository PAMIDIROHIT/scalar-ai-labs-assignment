"""
Format-Preserving Deterministic Synthetic Data Generators.

Authored by Rohit.

Generates realistic, format-accurate surrogate tokens for detected PII entities.
Deterministically seeded by the SHA-256 hash of the original entity value to ensure
exact repeatability across document processing runs.
"""

from __future__ import annotations

import hashlib
import random
from typing import Callable, Dict

from ..analyzers.checksums import compute_verhoeff_check_digit

__author__ = "Rohit"
__all__ = ["generate_synthetic_entity", "SYNTHETIC_GENERATOR_REGISTRY"]

# Curated synthetic pool for names
_SYNTHETIC_FIRST_NAMES = (
    "Aarav", "Isha", "Rohan", "Meera", "Kabir", "Ananya", "Vivaan", "Diya",
    "Arjun", "Saanvi", "Reyansh", "Aditi", "Kiaan", "Naina", "Dhruv", "Tara",
    "Ishaan", "Anaya", "Advait", "Myra", "Vihaan", "Kiara", "Aryan", "Nitya",
    "Rudra", "Sanya", "Yash", "Riya", "Devansh", "Avni", "Karan", "Pooja",
    "Nikhil", "Sneha", "Rahul", "Divya", "Manish", "Kavya", "Sameer", "Ira",
    "John", "Jane", "Peter", "Mary", "Robert", "Emily", "James", "Sarah",
    "Daniel", "Laura", "Thomas", "Anna", "Michael", "Clara", "Simon", "Ruth",
)

_SYNTHETIC_LAST_NAMES = (
    "Rao", "Iyer", "Menon", "Kapoor", "Bose", "Nair", "Sinha", "Chawla",
    "Verma", "Reddy", "Joshi", "Pillai", "Desai", "Bhatt", "Kulkarni", "Shetty",
    "Malhotra", "Chopra", "Saxena", "Trivedi", "Bansal", "Mehta", "Ghosh",
    "Rana", "Sethi", "Vora", "Dutta", "Rastogi", "Kaul", "Pandit",
    "Doe", "Smith", "Parker", "Johnson", "Wilson", "Davis", "Brown", "Miller",
    "Anderson", "Thomas", "Taylor", "Clarke", "Hughes", "Ward", "Price",
)

# Curated synthetic enterprise name components
_COMPANY_PREFIXES = (
    "Acme", "Pinnacle", "Summit", "Nexus", "Horizon", "Apex", "Sterling",
    "Vanguard", "Atlas", "Beacon", "Crestview", "Zenith", "Prism", "Trinity",
    "Paramount", "Meridian", "Quantum", "Starlight", "Pioneer", "Evergreen",
    "Northwind", "Ironbridge", "Baywood", "Calder", "Draycott", "Elmhurst",
    "Fairstead", "Glenmore", "Halcyon", "Inverness", "Jasper", "Kestrel",
    "Lyndon", "Mayfield", "Norbrook", "Oakhurst", "Penrose", "Quarry Hill",
    "Ravenswood", "Thornton",
)

_COMPANY_DOMAINS = (
    "", "", "Metals", "Polymers", "Logistics", "Engineering", "Textiles",
    "Chemicals", "Infra", "Systems", "Trading", "Components", "Materials",
    "Precision",
)

_COMPANY_LEGAL_SUFFIXES = (
    "Limited", "Private Limited", "Industries Limited", "Holdings Limited",
    "Enterprises", "Solutions Private Limited", "Capital", "Group", "LLP",
)

_SYNTHETIC_THOROUGHFARES = (
    "Main Street", "Oak Avenue", "Pine Road", "Elm Drive", "Cedar Lane",
    "Maple Court", "Birch Way", "Walnut Street", "Willow Road", "Aspen Rise",
)

_GEO_QUALIFIERS = (
    "", "North ", "South ", "East ", "West ", "New ", "Old ", "Upper ", "Lower ",
    "Port ", "Mount ", "Fort ", "Little ", "Great ",
)

_GEO_MUNICIPALITIES = (
    "Springfield", "Riverdale", "Lakewood", "Fairview", "Greenville",
    "Burlington", "Concord", "Dover", "Ashford", "Bramford", "Clearwater",
    "Elmsworth", "Hartley", "Kingsford", "Marlow", "Norbury", "Oakhaven",
    "Redfield", "Stonebrook", "Thornbury", "Westbrook", "Yarrow",
)

_SYNTHETIC_PROVINCES = ("Example State", "Sample State", "Test State", "Model State")

_GREGORIAN_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def _seed_rng(entity_type: str, original_value: str) -> random.Random:
    """Create a deterministic Pseudo-Random Number Generator seeded by SHA-256."""
    hash_digest = hashlib.sha256(f"{entity_type}:{original_value.lower()}".encode("utf-8")).digest()
    seed_integer = int.from_bytes(hash_digest[:8], "big")
    return random.Random(seed_integer)


def _create_synthetic_person(rng: random.Random, original_value: str) -> str:
    word_count = max(2, min(3, len(original_value.split())))
    first = rng.choice(_SYNTHETIC_FIRST_NAMES)
    surnames = rng.sample(_SYNTHETIC_LAST_NAMES, word_count - 1)
    return " ".join([first] + surnames)


def _create_synthetic_organization(rng: random.Random, original_value: str) -> str:
    prefix = rng.choice(_COMPANY_PREFIXES)
    domain = rng.choice(_COMPANY_DOMAINS)
    suffix = rng.choice(_COMPANY_LEGAL_SUFFIXES)
    elements = [prefix, domain, suffix]
    return " ".join(e for e in elements if e)


def _create_synthetic_location(rng: random.Random, original_value: str) -> str:
    if len(original_value) < 20 and "\n" not in original_value:
        return f"{rng.choice(_GEO_QUALIFIERS)}{rng.choice(_GEO_MUNICIPALITIES)}"
    building_no = rng.randint(1, 999)
    street = rng.choice(_SYNTHETIC_THOROUGHFARES)
    city = f"{rng.choice(_GEO_QUALIFIERS)}{rng.choice(_GEO_MUNICIPALITIES)}"
    state = rng.choice(_SYNTHETIC_PROVINCES)
    pincode = rng.randint(10000, 99999)
    return f"{building_no} {street}, {city}, {state} {pincode}"


def _create_synthetic_email(rng: random.Random, original_value: str) -> str:
    fname = rng.choice(_SYNTHETIC_FIRST_NAMES).lower()
    lname = rng.choice(_SYNTHETIC_LAST_NAMES).lower()
    return f"{fname}.{lname}@example.com"


def _create_synthetic_phone(rng: random.Random, original_value: str) -> str:
    digits = "".join(ch for ch in original_value if ch.isdigit())
    if original_value.strip().startswith("+") or digits.startswith("91"):
        return f"+91 {rng.randint(70000, 99999)} {rng.randint(10000, 99999)}"
    if 0 < len(digits) <= 8:
        return f"0{rng.randint(20, 99)} {rng.randint(100000, 999999)}"
    return f"0{rng.randint(20, 99)} {rng.randint(1000, 9999)} {rng.randint(1000, 9999)}"


def _create_synthetic_aadhaar(rng: random.Random, original_value: str) -> str:
    prefix = str(rng.randint(2, 9))
    body = prefix + "".join(str(rng.randint(0, 9)) for _ in range(10))
    valid_check_digit = compute_verhoeff_check_digit(body)
    full_aadhaar = body + valid_check_digit
    if " " in original_value:
        return f"{full_aadhaar[:4]} {full_aadhaar[4:8]} {full_aadhaar[8:]}"
    return full_aadhaar


def _create_synthetic_pan(rng: random.Random, original_value: str) -> str:
    letters = lambda count: "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(count))
    return f"{letters(3)}P{letters(1)}{rng.randint(1000, 9999)}{letters(1)}"


def _create_synthetic_gstin(rng: random.Random, original_value: str) -> str:
    letters = lambda count: "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(count))
    state_code = rng.randint(11, 37)
    return f"{state_code:02d}{letters(3)}P{letters(1)}{rng.randint(1000, 9999)}{letters(1)}1Z0"


def _create_synthetic_corporate_id(rng: random.Random, original_value: str) -> str:
    ownership = rng.choice("LU")
    industry = rng.randint(10000, 99999)
    state = rng.choice(("MH", "DL", "KA", "TN"))
    incorporation_year = rng.randint(1990, 2020)
    serial = rng.randint(100000, 999999)
    return f"{ownership}{industry}{state}{incorporation_year}PLC{serial}"


def _create_synthetic_dob(rng: random.Random, original_value: str) -> str:
    d, m, y = rng.randint(1, 28), rng.randint(1, 12), rng.randint(1960, 2000)
    if "/" in original_value:
        return f"{d:02d}/{m:02d}/{y}"
    if "-" in original_value:
        return f"{d:02d}-{m:02d}-{y}"
    return f"{_GREGORIAN_MONTHS[m - 1]} {d}, {y}"


def _create_synthetic_web_address(rng: random.Random, original_value: str) -> str:
    stem = rng.choice(_COMPANY_PREFIXES).lower()
    prefix = "https://" if original_value.lower().startswith("http") else ""
    www = "www." if "www." in original_value.lower() else ""
    return f"{prefix}{www}{stem}.example.com"


def _create_synthetic_card(rng: random.Random, original_value: str) -> str:
    return "4111 1111 1111 1111"


def _create_synthetic_ip(rng: random.Random, original_value: str) -> str:
    return f"203.0.113.{rng.randint(1, 254)}"


def _create_generic_surrogate(rng: random.Random, original_value: str) -> str:
    chars = []
    for ch in original_value:
        if ch.isdigit():
            chars.append(str(rng.randint(0, 9)))
        elif ch.isupper():
            chars.append(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ"))
        elif ch.islower():
            chars.append(rng.choice("abcdefghijkmnpqrstuvwxyz"))
        else:
            chars.append(ch)
    result = "".join(chars)
    return result if result != original_value else f"{result}X"


SYNTHETIC_GENERATOR_REGISTRY: Dict[str, Callable[[random.Random, str], str]] = {
    "PERSON": _create_synthetic_person,
    "ORGANIZATION": _create_synthetic_organization,
    "LOCATION": _create_synthetic_location,
    "ADDRESS": _create_synthetic_location,
    "EMAIL_ADDRESS": _create_synthetic_email,
    "PHONE_NUMBER": _create_synthetic_phone,
    "IN_MOBILE": _create_synthetic_phone,
    "IN_AADHAAR": _create_synthetic_aadhaar,
    "IN_PAN": _create_synthetic_pan,
    "IN_GSTIN": _create_synthetic_gstin,
    "IN_IFSC": lambda r, o: f"{''.join(r.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ') for _ in range(4))}0{r.randint(100000, 999999)}",
    "IN_PASSPORT": lambda r, o: f"{r.choice('ABCDEFGHJKLMNPRSTUVWY')}{r.randint(1000000, 9999999)}",
    "IN_VOTER_ID": lambda r, o: f"{''.join(r.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ') for _ in range(3))}{r.randint(1000000, 9999999)}",
    "CORPORATE_ID": _create_synthetic_corporate_id,
    "BANK_ACCOUNT": lambda r, o: f"{r.randint(10**11, 10**12 - 1)}",
    "REGISTRATION_ID": lambda r, o: f"IN{r.choice('ABMPR')}{r.randint(100000, 999999):06d}",
    "DATE_OF_BIRTH": _create_synthetic_dob,
    "WEB_ADDRESS": _create_synthetic_web_address,
    "URL": _create_synthetic_web_address,
    "CREDIT_CARD": _create_synthetic_card,
    "IP_ADDRESS": _create_synthetic_ip,
}


def generate_synthetic_entity(entity_type: str, raw_original: str) -> str:
    """Generate a format-preserving synthetic surrogate deterministically."""
    generator = SYNTHETIC_GENERATOR_REGISTRY.get(entity_type, _create_generic_surrogate)
    rng = _seed_rng(entity_type, raw_original)
    return generator(rng, raw_original)

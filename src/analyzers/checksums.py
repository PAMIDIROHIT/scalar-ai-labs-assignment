"""
Algorithmic Checksum and Structural Validators for Personal Identifiers.

Authored by Rohit.

Implements standard validation routines for statutory and financial identifiers:
- Verhoeff D5 Checksum (UIDAI Aadhaar)
- Mod-10 Luhn Checksum (ISO/IEC 7812 Payment Cards)
- Base-36 Checksum (Goods and Services Tax Identification Number - GSTIN)
- Structural and Holder Class Validations (Income Tax PAN, IFSC, Mobile, Passport, EPIC Voter ID)
"""

from __future__ import annotations

import re
from typing import Callable, Dict

__author__ = "Rohit"
__all__ = [
    "evaluate_aadhaar_number",
    "evaluate_pan_format",
    "evaluate_gstin_checksum",
    "evaluate_luhn_checksum",
    "evaluate_ifsc_code",
    "evaluate_indian_passport",
    "evaluate_voter_card_id",
    "evaluate_indian_mobile",
    "compute_verhoeff_check_digit",
    "calculate_verhoeff_residue",
    "VERIFIERS",
]

# ---------------------------------------------------------------------------
# Verhoeff Algorithm Tables (Dihedral Group D5 Operations)
# ---------------------------------------------------------------------------

# Multiplication / Cayley Table for Group D5
_D5_MULTIPLICATION_MATRIX = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)

# Permutation Table for Positional Weighting
_D5_PERMUTATION_MATRIX = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

# Inversion Table for deriving check digits
_D5_INVERSE_TABLE = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def _sanitize_digits(raw_input: str) -> str:
    """Extract numeric digits from arbitrary input string."""
    return re.sub(r"\D", "", raw_input)


def calculate_verhoeff_residue(numeric_sequence: str) -> int:
    """
    Calculate the Verhoeff checksum residue across a sequence of digits.
    A valid number produces a residue of 0.
    """
    accumulator = 0
    for position_index, digit_char in enumerate(reversed(numeric_sequence)):
        digit_value = int(digit_char)
        permutation_row = _D5_PERMUTATION_MATRIX[position_index % 8]
        permuted_digit = permutation_row[digit_value]
        accumulator = _D5_MULTIPLICATION_MATRIX[accumulator][permuted_digit]
    return accumulator


def compute_verhoeff_check_digit(base_digits: str) -> str:
    """
    Generate the trailing check digit required to make base_digits a valid Verhoeff string.
    Appends a temporary '0' to compute the needed inverse check character.
    """
    residue = calculate_verhoeff_residue(base_digits + "0")
    return str(_D5_INVERSE_TABLE[residue])


def evaluate_aadhaar_number(candidate: str) -> bool:
    """
    Validate 12-digit Indian Aadhaar number using UIDAI rules:
    - Exactly 12 digits
    - Never begins with 0 or 1
    - Passes Verhoeff D5 checksum
    """
    cleaned_digits = _sanitize_digits(candidate)
    if len(cleaned_digits) != 12 or cleaned_digits[0] in ("0", "1"):
        return False
    return calculate_verhoeff_residue(cleaned_digits) == 0


# ---------------------------------------------------------------------------
# Indian Income Tax Permanent Account Number (PAN)
# ---------------------------------------------------------------------------

_VALID_PAN_HOLDER_CATEGORIES = frozenset("PCHFATBLJGK")
_PAN_STRUCTURE_REGEX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


def evaluate_pan_format(candidate: str) -> bool:
    """
    Validate Indian PAN syntax (5 letters, 4 digits, 1 letter) and holder entity code:
    - 4th character must be one of:
      P (Individual), C (Company), H (HUF), F (Firm), A (AOP), T (Trust),
      B (BOI), L (Local Authority), J (Artificial Juridical), G (Govt), K (Krish Trust)
    """
    normalized = candidate.strip().upper().replace(" ", "")
    if not _PAN_STRUCTURE_REGEX.match(normalized):
        return False
    holder_category = normalized[3]
    return holder_category in _VALID_PAN_HOLDER_CATEGORIES


# ---------------------------------------------------------------------------
# Indian Goods and Services Tax Identification Number (GSTIN)
# ---------------------------------------------------------------------------

_GSTIN_STRUCTURE_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
_BASE36_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def evaluate_gstin_checksum(candidate: str) -> bool:
    """
    Validate 15-character Indian GSTIN with state prefix (01-38) and base-36 weighted checksum.
    """
    normalized = candidate.strip().upper().replace(" ", "")
    if not _GSTIN_STRUCTURE_REGEX.match(normalized):
        return False

    state_code = int(normalized[:2])
    if not (1 <= state_code <= 38):
        return False

    accumulated_weight = 0
    for idx, char_token in enumerate(normalized[:14]):
        char_val = _BASE36_ALPHABET.index(char_token)
        factor = 2 if (idx % 2 == 1) else 1
        product = char_val * factor
        quotient = product // 36
        remainder = product % 36
        accumulated_weight += quotient + remainder

    check_residue = (36 - (accumulated_weight % 36)) % 36
    expected_check_char = _BASE36_ALPHABET[check_residue]
    return normalized[14] == expected_check_char


# ---------------------------------------------------------------------------
# ISO/IEC 7812 Luhn Checksum (Payment Cards)
# ---------------------------------------------------------------------------

def evaluate_luhn_checksum(candidate: str) -> bool:
    """
    Validate payment card numbers using standard Luhn mod-10 formula.
    Supports numbers between 13 and 19 digits.
    """
    numeric_string = _sanitize_digits(candidate)
    if not (13 <= len(numeric_string) <= 19):
        return False

    running_total = 0
    for reverse_idx, digit_token in enumerate(reversed(numeric_string)):
        digit_val = int(digit_token)
        if reverse_idx % 2 == 1:
            digit_val *= 2
            if digit_val > 9:
                digit_val -= 9
        running_total += digit_val

    return (running_total % 10) == 0


# ---------------------------------------------------------------------------
# Structured Indian Telecommunication & Document Identifiers
# ---------------------------------------------------------------------------

_IFSC_CODE_REGEX = re.compile(r"^[A-Z]{4}0[0-9A-Z]{6}$")
_INDIAN_PASSPORT_REGEX = re.compile(r"^[A-PR-WY][0-9]{7}$")
_EPIC_VOTER_ID_REGEX = re.compile(r"^[A-Z]{3}[0-9]{7}$")
_INDIAN_MOBILE_REGEX = re.compile(r"^[6-9][0-9]{9}$")


def evaluate_ifsc_code(candidate: str) -> bool:
    """
    Validate Indian Financial System Code (IFSC):
    4-letter bank code + '0' (reserved) + 6-character branch code.
    """
    cleaned = candidate.strip().upper().replace(" ", "")
    return bool(_IFSC_CODE_REGEX.match(cleaned))


def evaluate_indian_passport(candidate: str) -> bool:
    """
    Validate Indian Passport Number (1 letter + 7 digits, avoiding unused letters Q, X, Z).
    """
    cleaned = candidate.strip().upper().replace(" ", "")
    return bool(_INDIAN_PASSPORT_REGEX.match(cleaned))


def evaluate_voter_card_id(candidate: str) -> bool:
    """
    Validate Election Photo Identity Card (EPIC) voter ID: 3 uppercase letters + 7 digits.
    """
    cleaned = candidate.strip().upper().replace(" ", "")
    return bool(_EPIC_VOTER_ID_REGEX.match(cleaned))


def evaluate_indian_mobile(candidate: str) -> bool:
    """
    Validate Indian 10-digit mobile number starting with 6, 7, 8, or 9.
    Strips optional +91 or leading 0 prefix.
    """
    digits = _sanitize_digits(candidate)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    return bool(_INDIAN_MOBILE_REGEX.match(digits))


# Dispatch mapping for entity recognizers
VERIFIERS: Dict[str, Callable[[str], bool]] = {
    "IN_AADHAAR": evaluate_aadhaar_number,
    "IN_PAN": evaluate_pan_format,
    "IN_GSTIN": evaluate_gstin_checksum,
    "CREDIT_CARD": evaluate_luhn_checksum,
    "IN_IFSC": evaluate_ifsc_code,
    "IN_PASSPORT": evaluate_indian_passport,
    "IN_VOTER_ID": evaluate_voter_card_id,
    "IN_MOBILE": evaluate_indian_mobile,
}

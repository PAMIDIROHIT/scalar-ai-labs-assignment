"""
Unit Test Suite: Algorithmic Checksum and Identifier Validators.

Authored by Rohit.
"""

import random
import pytest

from src.analyzers.checksums import (
    compute_verhoeff_check_digit,
    calculate_verhoeff_residue,
    evaluate_aadhaar_number,
    evaluate_gstin_checksum,
    evaluate_ifsc_code,
    evaluate_indian_mobile,
    evaluate_indian_passport,
    evaluate_luhn_checksum,
    evaluate_pan_format,
    evaluate_voter_card_id,
)


class TestAadhaarVerhoeffValidator:
    """Verifies D5 dihedral group matrix calculations for Aadhaar."""

    def test_valid_aadhaar_with_spaces_and_digits(self):
        assert evaluate_aadhaar_number("3141 5926 5351")
        assert evaluate_aadhaar_number("314159265351")

    def test_invalid_check_digit_fails(self):
        assert not evaluate_aadhaar_number("3141 5926 5352")

    def test_reserved_prefix_digits_rejected(self):
        # UIDAI reserves 0 and 1
        assert not evaluate_aadhaar_number("094365933461")
        assert not evaluate_aadhaar_number("194365933461")

    def test_invalid_length_rejected(self):
        assert not evaluate_aadhaar_number("31415926535")
        assert not evaluate_aadhaar_number("3141592653510")

    def test_check_digit_generator_produces_zero_residue(self):
        base_eleven = "31415926535"
        check_char = compute_verhoeff_check_digit(base_eleven)
        full_number = base_eleven + check_char
        assert calculate_verhoeff_residue(full_number) == 0
        assert evaluate_aadhaar_number(full_number)

    def test_statistical_rejection_of_random_runs(self):
        rng = random.Random(42)
        random_candidates = [str(rng.randint(2 * 10**11, 10**12 - 1)) for _ in range(10_000)]
        passed = sum(evaluate_aadhaar_number(c) for c in random_candidates)
        # Verhoeff rejects ~90% of random 12-digit numbers
        assert (passed / len(random_candidates)) < 0.12


class TestIncomeTaxPanValidator:
    """Verifies PAN structural grammar and holder category encoding."""

    def test_valid_individual_pan(self):
        assert evaluate_pan_format("ABCPD1234E")

    def test_valid_company_pan(self):
        assert evaluate_pan_format("AAACC1234F")

    def test_invalid_holder_category_rejected(self):
        # 'Z' is not a legal holder class character
        assert not evaluate_pan_format("ABCZD1234E")

    def test_malformed_length_and_structure_rejected(self):
        assert not evaluate_pan_format("ABCDE1234")
        assert not evaluate_pan_format("ABCD12345F")
        assert not evaluate_pan_format("12345ABCDE")


class TestCommercialAndStatutoryIdentifiers:
    """Verifies GSTIN base-36, payment card Luhn, IFSC, passport, and voter IDs."""

    def test_luhn_mod10_algorithm(self):
        assert evaluate_luhn_checksum("4539578763621486")
        assert not evaluate_luhn_checksum("4539578763621487")

    def test_gstin_base36_checksum(self):
        assert evaluate_gstin_checksum("27AAPFU0939F1ZV")
        assert not evaluate_gstin_checksum("27AAPFU0939F1ZX")

    def test_ifsc_code_structure(self):
        assert evaluate_ifsc_code("HDFC0001234")
        assert not evaluate_ifsc_code("HDFC1001234")

    def test_indian_mobile_series(self):
        assert evaluate_indian_mobile("+91 9876543210")
        assert evaluate_indian_mobile("09876543210")
        assert not evaluate_indian_mobile("1234567890")

    def test_passport_structure(self):
        assert evaluate_indian_passport("A1234567")
        assert not evaluate_indian_passport("Q1234567")
        assert not evaluate_indian_passport("A123456")

    def test_voter_card_id(self):
        assert evaluate_voter_card_id("ABC1234567")
        assert not evaluate_voter_card_id("AB12345678")

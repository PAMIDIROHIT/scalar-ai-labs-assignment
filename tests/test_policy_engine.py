"""
Unit Test Suite: Policy Decisions, Glossary Mining, and Suppression Heuristics.

Authored by Rohit.
"""

import pytest

from src.analyzers.sanitization_policy import SanitizationPolicy


@pytest.fixture
def populated_glossary_policy():
    """Build a policy initialized with standard financial prospectus glossary rows."""
    glossary_table = [
        ["Term", "Description"],
        ["ASBA", "Application Supported by Blocked Amount, the mechanism by which"],
        ["Equity Shares", "The equity shares of our Company of face value five rupees each"],
        ["Working Day", "All days on which commercial banks in Mumbai are open for business"],
        ["BookRunningLeadManagers", "The book running lead managers to the Offer, namely"],
        ["Red Herring Prospectus", "This red herring prospectus dated December 2025 issued"],
        ["Exemplar", "Exemplar Wealth Management Limited"],
        ["Corporate Promoter", "Riverside Industrial Park VI Private Limited"],
    ]
    return SanitizationPolicy().learn_from([], glossary_table)


class TestGlossaryMiningAndAliases:
    """Verifies that glossary terms are allow-listed while company abbreviations become aliases."""

    def test_glossary_terms_are_learned(self, populated_glossary_policy):
        assert populated_glossary_policy.is_defined_term("ASBA")
        assert populated_glossary_policy.is_defined_term("Working Day")

    def test_run_together_pascal_case_terms_are_split(self, populated_glossary_policy):
        assert populated_glossary_policy.is_defined_term("Book Running Lead Managers")

    def test_company_abbreviation_not_allowlisted_but_aliased(self, populated_glossary_policy):
        assert not populated_glossary_policy.is_defined_term("Exemplar")
        assert populated_glossary_policy.entity_aliases.get("Exemplar") == "Exemplar Wealth Management Limited"

    def test_role_definitions_are_not_aliased(self, populated_glossary_policy):
        assert "Corporate Promoter" not in populated_glossary_policy.entity_aliases

    def test_defined_term_fragments_are_protected(self, populated_glossary_policy):
        assert populated_glossary_policy.should_redact("ORGANIZATION", "Red Herring") is False


class TestFieldCaptionSuppression:
    """Verifies that field captions are never redacted as data values."""

    def test_telephone_caption_suppressed(self, populated_glossary_policy):
        assert not populated_glossary_policy.should_redact("PHONE_NUMBER", "Telephone")
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "Telephone")

    def test_standard_table_captions(self, populated_glossary_policy):
        for label in ("Website", "Email", "Name", "Contact Person", "Registered Office"):
            assert not populated_glossary_policy.should_redact("ORGANIZATION", label), label

    def test_identifier_scheme_names_are_captions(self, populated_glossary_policy):
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "Aadhaar")
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "PAN")

    def test_digit_requiring_types_without_digits_suppressed(self, populated_glossary_policy):
        assert not populated_glossary_policy.should_redact("IN_AADHAAR", "Aadhaar")
        assert populated_glossary_policy.should_redact("IN_AADHAAR", "3141 5926 5351")


class TestGeographicAddressFiltering:
    """Verifies that bare city/state names are ignored while doorstep addresses are kept."""

    def test_bare_places_not_redacted(self, populated_glossary_policy):
        for place in ("Mumbai", "Maharashtra", "Pune", "Bombay"):
            assert populated_glossary_policy.is_bare_place("LOCATION", place), place

    def test_doorstep_address_with_number_recognized(self, populated_glossary_policy):
        assert not populated_glossary_policy.is_bare_place(
            "LOCATION", "11/3, Village Kharoli, Chakan Taluka - Khed, Pune - 410 501"
        )


class TestProseAndPublicInstitutions:
    """Verifies that public regulators are preserved while private parties are redacted."""

    def test_public_regulators_preserved(self, populated_glossary_policy):
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "SEBI")
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "BSE Limited")
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "National Stock Exchange of India Limited")

    def test_private_commercial_firms_redacted(self, populated_glossary_policy):
        for corp in (
            "Exemplar Wealth Management Limited",
            "Lakeside Motors and Electricals Private Limited",
            "Example & Partners LLP",
            "Riverside Industrial Park VI Private Limited",
        ):
            assert populated_glossary_policy.should_redact("ORGANIZATION", corp), corp

    def test_prose_sentences_not_redacted_as_names(self, populated_glossary_policy):
        assert populated_glossary_policy.is_prose_phrase("ORGANIZATION", "The face value of the Equity Shares")
        assert not populated_glossary_policy.should_redact("ORGANIZATION", "the Securities and Exchange Board")

    def test_uppercase_names_on_cover_retained(self, populated_glossary_policy):
        assert populated_glossary_policy.should_redact("PERSON", "ARUN GANESH PRABHU")


class TestTransactionReferences:
    """Verifies that transaction/invoice/order numbers are preserved."""

    def test_order_and_ticket_numbers_preserved(self, populated_glossary_policy):
        assert not populated_glossary_policy.should_redact("CORPORATE_ID", "481920", "Order No. ")
        assert not populated_glossary_policy.should_redact("CORPORATE_ID", "77321", "Ticket Number: ")

    def test_personal_identifiers_in_transaction_context_still_redacted(self, populated_glossary_policy):
        assert populated_glossary_policy.should_redact("IN_AADHAAR", "3141 5926 5351", "Order No. ")
        assert populated_glossary_policy.should_redact("EMAIL_ADDRESS", "person@example.com", "Ticket No. ")

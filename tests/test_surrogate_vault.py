"""
Unit Test Suite: Surrogate Vault Consistency and Synthetic Generators.

Authored by Rohit.
"""

from src.analyzers.checksums import evaluate_aadhaar_number
from src.sanitizers.surrogate_vault import SurrogateVault
from src.sanitizers.synthetic_generators import generate_synthetic_entity


class TestSurrogateVaultConsistency:
    """Verifies bijection and collision resistance of the surrogate vault."""

    def test_same_entity_resolves_to_identical_surrogate(self):
        vault = SurrogateVault()
        first_token = vault.get_or_create("ORGANIZATION", "ICICI Bank Limited")
        assert vault.get_or_create("ORGANIZATION", "  icici bank limited  ") == first_token

    def test_distinct_entities_receive_distinct_surrogates(self):
        vault = SurrogateVault()
        tokens = {
            vault.get_or_create("PERSON", f"Candidate Subject {idx}")
            for idx in range(500)
        }
        assert len(tokens) == 500
        assert vault.find_collisions() == []

    def test_large_pool_exhaustion_completes_safely(self):
        vault = SurrogateVault()
        tokens = {
            vault.get_or_create("LOCATION", f"Distinct Street {i}")
            for i in range(300)
        }
        assert len(tokens) == 300

    def test_alias_shares_canonical_surrogate(self):
        vault = SurrogateVault()
        full_token = vault.get_or_create("ORGANIZATION", "Exemplar Wealth Management Limited")
        vault.register_alias("Exemplar", "Exemplar Wealth Management Limited")
        assert vault.mapping["exemplar"] == full_token
        assert vault.find_collisions() == []


class TestSyntheticDataGenerators:
    """Verifies format preservation and determinism of generated surrogates."""

    def test_generation_determinism(self):
        res1 = generate_synthetic_entity("PERSON", "Priya Deshmukh")
        res2 = generate_synthetic_entity("PERSON", "Priya Deshmukh")
        assert res1 == res2

    def test_synthetic_aadhaar_passes_verhoeff_checksum(self):
        fake_aadhaar = generate_synthetic_entity("IN_AADHAAR", "3141 5926 5351")
        assert evaluate_aadhaar_number(fake_aadhaar)

    def test_synthetic_email_uses_reserved_documentation_domain(self):
        fake_email = generate_synthetic_entity("EMAIL_ADDRESS", "executive@enterprise.com")
        assert fake_email.endswith("@example.com")

    def test_synthetic_phone_maintains_country_code_prefix(self):
        fake_phone = generate_synthetic_entity("PHONE_NUMBER", "+91 22 30752929")
        assert fake_phone.startswith("+91")

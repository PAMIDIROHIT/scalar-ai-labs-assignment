"""
Bidirectional Consistent Surrogate Vault.

Authored by Rohit.

Guarantees 1-to-1 bijection between real entity values and synthetic surrogates:
- Identical real entity values resolve to identical synthetic tokens everywhere.
- Disparate real entities never collide onto the same synthetic token.
- Handles entity aliases and morphological variants seamlessly.
"""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

from .synthetic_generators import generate_synthetic_entity

__author__ = "Rohit"
__all__ = ["SurrogateVault"]


class SurrogateVault:
    """Deterministic, collision-resistant surrogate registry."""

    MAX_COLLISION_RETRIES: int = 64

    def __init__(self) -> None:
        self._original_to_surrogate: Dict[str, str] = {}
        self._surrogate_to_original: Dict[str, str] = {}
        self._aliased_keys: Set[str] = set()

    @staticmethod
    def _normalize_key(input_text: str) -> str:
        return " ".join(input_text.split()).lower()

    def get_or_create(self, entity_type: str, raw_original: str) -> str:
        """Retrieve existing surrogate or generate and register a fresh unique surrogate."""
        normalized_key = self._normalize_key(raw_original)
        if normalized_key in self._original_to_surrogate:
            return self._original_to_surrogate[normalized_key]

        initial_candidate = generate_synthetic_entity(entity_type, raw_original)
        unique_surrogate = self._resolve_collision(initial_candidate, entity_type, raw_original)

        self._original_to_surrogate[normalized_key] = unique_surrogate
        self._surrogate_to_original[unique_surrogate] = normalized_key
        return unique_surrogate

    # Backwards compatibility alias
    surrogate_for = get_or_create

    def register_alias(self, variant_text: str, canonical_target: str) -> None:
        """Map a spelling variant or abbreviation to the canonical entity's surrogate."""
        variant_key = self._normalize_key(variant_text)
        canonical_key = self._normalize_key(canonical_target)

        if variant_key == canonical_key or canonical_key not in self._original_to_surrogate:
            return

        self._original_to_surrogate[variant_key] = self._original_to_surrogate[canonical_key]
        self._aliased_keys.add(variant_key)

    # Backwards compatibility alias
    alias = register_alias

    def _resolve_collision(self, candidate: str, entity_type: str, raw_original: str) -> str:
        """Ensure the candidate surrogate is not claimed by any other distinct entity."""
        if candidate not in self._surrogate_to_original:
            return candidate

        # Salted retry loop
        for attempt_idx in range(1, self.MAX_COLLISION_RETRIES):
            salted_value = f"{raw_original}#salt{attempt_idx}"
            retry_candidate = generate_synthetic_entity(entity_type, salted_value)
            if retry_candidate not in self._surrogate_to_original:
                return retry_candidate

        # Deterministic numeric suffix fallback
        counter = 2
        while f"{candidate} {counter}" in self._surrogate_to_original:
            counter += 1
        return f"{candidate} {counter}"

    @property
    def mapping(self) -> Dict[str, str]:
        """Expose current mapping table of normalized real entities to surrogates."""
        return dict(self._original_to_surrogate)

    def find_collisions(self) -> List[Tuple[str, List[str]]]:
        """Detect any duplicate allocations across distinct entities (excluding aliases)."""
        inverted_groups: Dict[str, List[str]] = {}
        for original, surrogate in self._original_to_surrogate.items():
            if original in self._aliased_keys:
                continue
            inverted_groups.setdefault(surrogate, []).append(original)
        return [(surr, origs) for surr, origs in inverted_groups.items() if len(origs) > 1]

    # Backwards compatibility alias
    collisions = find_collisions

    def __len__(self) -> int:
        return len(self._original_to_surrogate)

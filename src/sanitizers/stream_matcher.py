"""
High-Performance Token Stream Matcher and Replacer.

Authored by Rohit.

Compiles an optimized longest-first regex matcher across entity mappings with
word boundary safety and whitespace normalization.
"""

from __future__ import annotations

import re
from typing import Dict, List, Mapping, Optional, Tuple

__author__ = "Rohit"
__all__ = ["TokenStreamMatcher", "ReplacementSpan", "EntityMatcher"]

ReplacementSpan = Tuple[int, int, str]  # (start_index, end_index, replacement_text)


class TokenStreamMatcher:
    """Compiled search-and-replace engine for multi-term entity mappings."""

    def __init__(self, entity_map: Mapping[str, str]) -> None:
        self._entity_map: Dict[str, str] = dict(entity_map)
        self._compiled_regex = self._build_composite_regex(self._entity_map)

    @staticmethod
    def _build_composite_regex(entity_map: Mapping[str, str]) -> Optional[re.Pattern]:
        if not entity_map:
            return None

        regex_clauses: List[str] = []
        # Sort longest first so greedy alternations prefer specific multi-word entities
        for raw_target in sorted(entity_map.keys(), key=len, reverse=True):
            escaped_body = re.escape(raw_target.strip())
            # Allow flexible whitespace within targets
            normalized_body = re.sub(r"(?:\\[ ])+", r"\\s+", escaped_body)
            left_boundary = r"(?<![A-Za-z0-9])" if raw_target[:1].isalnum() else ""
            right_boundary = r"(?![A-Za-z0-9])" if raw_target[-1:].isalnum() else ""
            regex_clauses.append(f"{left_boundary}(?:{normalized_body}){right_boundary}")

        return re.compile("|".join(regex_clauses), re.IGNORECASE)

    def find_matches(self, source_text: str) -> List[ReplacementSpan]:
        """Locate non-overlapping replacement spans in document order."""
        if not self._compiled_regex or not source_text:
            return []

        discovered_spans: List[ReplacementSpan] = []
        for match_obj in self._compiled_regex.finditer(source_text):
            start_pos, end_pos = match_obj.start(), match_obj.end()
            if self._is_embedded_in_email(source_text, start_pos, end_pos):
                continue

            normalized_matched_key = " ".join(match_obj.group(0).split()).lower()
            surrogate_value = self._entity_map.get(normalized_matched_key)
            if surrogate_value is None:
                surrogate_value = self._fallback_key_lookup(normalized_matched_key)

            if surrogate_value is not None:
                discovered_spans.append((start_pos, end_pos, surrogate_value))

        return discovered_spans

    # Backwards compatibility alias
    find = find_matches

    @staticmethod
    def _is_embedded_in_email(text: str, start: int, end: int) -> bool:
        """Prevent fragment replacement from corrupting an email address local part."""
        if "@" in text[start:end]:
            return False
        prev_char = text[start - 1] if start > 0 else ""
        next_char = text[end] if end < len(text) else ""
        return prev_char == "@" or next_char == "@"

    def _fallback_key_lookup(self, search_key: str) -> Optional[str]:
        for original_key, val in self._entity_map.items():
            if " ".join(original_key.split()).lower() == search_key:
                return val
        return None

    def transform(self, source_text: str) -> Tuple[str, int]:
        """Apply all mapped entity replacements to source_text from right to left."""
        spans = self.find_matches(source_text)
        transformed = source_text
        for start_pos, end_pos, surrogate in reversed(spans):
            transformed = transformed[:start_pos] + surrogate + transformed[end_pos:]
        return transformed, len(spans)

    # Backwards compatibility alias
    apply = transform

    def __len__(self) -> int:
        return len(self._entity_map)


# Compatibility alias
EntityMatcher = TokenStreamMatcher

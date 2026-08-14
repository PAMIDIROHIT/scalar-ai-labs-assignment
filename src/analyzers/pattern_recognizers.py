"""
Pattern and Context-Driven Entity Recognizers.

Authored by Rohit.

Implements two-stage verification: regular expressions propose candidate spans,
and cryptographic/checksum validators certify validity before entity promotion.
Also includes context-aware date of birth recognition.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

try:
    from presidio_analyzer import (
        EntityRecognizer,
        Pattern,
        PatternRecognizer,
        RecognizerResult,
    )
except ImportError:
    # Lightweight stub classes for environments where Presidio isn't required for unit tests
    class Pattern:  # type: ignore
        def __init__(self, name: str, regex: str, score: float):
            self.name = name
            self.regex = regex
            self.score = score

    class PatternRecognizer:  # type: ignore
        def __init__(self, supported_entity: str, patterns=None, context=None, supported_language="en", name=""):
            self.supported_entity = supported_entity
            self.patterns = patterns or []
            self.context = context or []
            self.supported_language = supported_language
            self.name = name

    class EntityRecognizer:  # type: ignore
        def __init__(self, supported_entities=None, supported_language="en", name=""):
            self.supported_entities = supported_entities or []
            self.supported_language = supported_language
            self.name = name

    class RecognizerResult:  # type: ignore
        def __init__(self, entity_type: str, start: int, end: int, score: float):
            self.entity_type = entity_type
            self.start = start
            self.end = end
            self.score = score

from . import checksums

__author__ = "Rohit"
__all__ = [
    "IdentifierSpecification",
    "RECOGNIZER_DEFINITIONS",
    "create_pattern_recognizers",
    "BirthDateEntityRecognizer",
]


@dataclass(frozen=True)
class IdentifierSpecification:
    """Descriptor defining candidate regexes, confidence, context keywords, and verifier."""

    entity_name: str
    patterns: Sequence[Tuple[str, str, float]]  # (descriptor, regex_str, base_confidence)
    context_tokens: Sequence[str] = field(default_factory=tuple)
    verifier_fn: Optional[Callable[[str], bool]] = None


RECOGNIZER_DEFINITIONS: List[IdentifierSpecification] = [
    IdentifierSpecification(
        entity_name="IN_AADHAAR",
        patterns=[("aadhaar_standard_12d", r"\b[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}\b", 0.30)],
        context_tokens=["aadhaar", "aadhar", "uid", "uidai", "unique identification", "national identity"],
        verifier_fn=checksums.evaluate_aadhaar_number,
    ),
    IdentifierSpecification(
        entity_name="IN_PAN",
        patterns=[("pan_standard_10c", r"\b[A-Z]{5}\d{4}[A-Z]\b", 0.40)],
        context_tokens=["pan", "permanent account number", "income tax", "pan card", "tin"],
        verifier_fn=checksums.evaluate_pan_format,
    ),
    IdentifierSpecification(
        entity_name="IN_GSTIN",
        patterns=[("gstin_standard_15c", r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b", 0.40)],
        context_tokens=["gst", "gstin", "goods and services tax", "tax invoice"],
        verifier_fn=checksums.evaluate_gstin_checksum,
    ),
    IdentifierSpecification(
        entity_name="IN_IFSC",
        patterns=[("ifsc_standard_11c", r"\b[A-Z]{4}0[0-9A-Z]{6}\b", 0.35)],
        context_tokens=["ifsc", "ifsc code", "bank branch", "rtgs", "neft", "imps"],
        verifier_fn=checksums.evaluate_ifsc_code,
    ),
    IdentifierSpecification(
        entity_name="IN_PASSPORT",
        patterns=[("passport_standard_8c", r"\b[A-PR-WY]\d{7}\b", 0.20)],
        context_tokens=["passport", "passport no", "travel document", "place of issue"],
        verifier_fn=checksums.evaluate_indian_passport,
    ),
    IdentifierSpecification(
        entity_name="IN_VOTER_ID",
        patterns=[("voter_epic_10c", r"\b[A-Z]{3}\d{7}\b", 0.25)],
        context_tokens=["voter", "voter id", "epic", "election commission", "electoral"],
        verifier_fn=checksums.evaluate_voter_card_id,
    ),
    IdentifierSpecification(
        entity_name="CREDIT_CARD",
        patterns=[("payment_card_luhn", r"\b(?:\d[ -]?){12,18}\d\b", 0.20)],
        context_tokens=["card", "credit card", "debit card", "visa", "mastercard", "amex", "cvv"],
        verifier_fn=checksums.evaluate_luhn_checksum,
    ),
    IdentifierSpecification(
        entity_name="CORPORATE_ID",
        patterns=[("cin_standard_21c", r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b", 0.60)],
        context_tokens=["cin", "corporate identity", "registration number", "roc", "mca"],
    ),
]


class VerifiedPatternRecognizer(PatternRecognizer):
    """Presidio-compatible recognizer that mandates algorithmic validation."""

    def __init__(self, spec: IdentifierSpecification) -> None:
        super().__init__(
            supported_entity=spec.entity_name,
            patterns=[Pattern(label, reg, conf) for label, reg, conf in spec.patterns],
            context=list(spec.context_tokens),
            supported_language="en",
            name=f"Verified{spec.entity_name}Recognizer",
        )
        self._verifier = spec.verifier_fn

    def validate_result(self, pattern_text: str) -> Optional[bool]:
        if self._verifier is None:
            return None
        return self._verifier(pattern_text)


def create_pattern_recognizers() -> List[PatternRecognizer]:
    """Instantiate pattern recognizers for all configured specifications."""
    return [VerifiedPatternRecognizer(spec) for spec in RECOGNIZER_DEFINITIONS]


class BirthDateEntityRecognizer(EntityRecognizer):
    """
    Precision Date of Birth recognizer.
    Only fires when chronological dates are situated in close proximity to birth-related cues.
    """

    LOOKBACK_WINDOW: int = 60

    _CHRONO_PATTERNS = (
        re.compile(
            r"\b(?:January|February|March|April|May|June|July|August|September|"
            r"October|November|December)\s+\d{1,2},?\s+\d{4}\b",
            re.IGNORECASE,
        ),
        re.compile(r"\b\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\b"),
        re.compile(r"\b\d{4}[/\-]\d{1,2}[/\-]\d{1,2}\b"),
    )

    _BIRTH_CUES = re.compile(
        r"\b(?:date of birth|dob|d\.o\.b|born on|born in|birth date|birthday|"
        r"birthday\s*date|जन्म\s*तिथि|जन्म\s*की\s*तारीख)\b",
        re.IGNORECASE,
    )

    def __init__(self) -> None:
        super().__init__(
            supported_entities=["DATE_OF_BIRTH"],
            supported_language="en",
            name="PrecisionBirthDateRecognizer",
        )

    def load(self) -> None:
        pass

    def analyze(self, text: str, entities=None, nlp_artifacts=None) -> List[RecognizerResult]:
        detected_spans: List[RecognizerResult] = []
        for chrono_regex in self._CHRONO_PATTERNS:
            for match in chrono_regex.finditer(text):
                search_start = max(0, match.start() - self.LOOKBACK_WINDOW)
                search_end = min(len(text), match.end() + self.LOOKBACK_WINDOW)
                surrounding_text = text[search_start:search_end]
                if self._BIRTH_CUES.search(surrounding_text):
                    detected_spans.append(
                        RecognizerResult(
                            entity_type="DATE_OF_BIRTH",
                            start=match.start(),
                            end=match.end(),
                            score=0.95,
                        )
                    )
        return detected_spans

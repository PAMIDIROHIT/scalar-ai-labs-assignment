"""
Core Document Sanitization Engine.

Authored by Rohit.

Orchestrates the complete document privacy workflow:
1. OpenXML structure & media extraction
2. Heuristic glossary & domain-vocabulary learning
3. Multi-layer entity recognition (zero-shot NER + verified algorithmic patterns + unambiguous sweep)
4. Context-aware policy suppression
5. Address block coalescing
6. Multi-variant canonicalization and deterministic surrogate mapping
7. Embedded media OCR / QR / facial redaction
8. In-place OpenXML XML run reconstruction
"""

from __future__ import annotations

import logging
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from .analyzers.registry import SUPPORTED_ENTITY_TYPES, build_text_analyzer
from .analyzers.sanitization_policy import SanitizationPolicy
from .documents.docx_composer import DocxComposer
from .documents.docx_parser import (
    consolidate_document_text,
    extract_field_instructions,
    extract_table_cell_matrix,
    read_embedded_media,
    read_paragraph_list,
)
from .documents.media_sanitizer import (
    MediaSanitizer,
    create_blank_image_replacement,
)
from .sanitizers.surrogate_vault import SurrogateVault

logger = logging.getLogger(__name__)

__author__ = "Rohit"
__all__ = [
    "SanitizationEngine",
    "SanitizationResult",
    "ExtractedEntitySpan",
    "RedactionPipeline",
    "RedactionOutcome",
    "Detection",
]

_STRUCTURED_IDENTIFIER_TYPES = frozenset({
    "EMAIL_ADDRESS", "PHONE_NUMBER", "IN_MOBILE", "IN_AADHAAR", "IN_PAN",
    "IN_GSTIN", "IN_IFSC", "IN_PASSPORT", "IN_VOTER_ID", "CREDIT_CARD",
    "IBAN_CODE", "IP_ADDRESS", "CORPORATE_ID", "URL", "WEB_ADDRESS",
    "DATE_OF_BIRTH",
})


@dataclass
class ExtractedEntitySpan:
    """Individual entity span located in document text."""

    entity_type: str
    start: int
    end: int
    score: float
    text: str


# Backwards compatibility alias
Detection = ExtractedEntitySpan


@dataclass
class SanitizationResult:
    """Complete summary outcome from a document sanitization run."""

    input_path: str
    output_path: str
    detections: List[ExtractedEntitySpan] = field(default_factory=list)
    suppressed: List[Tuple[ExtractedEntitySpan, List[str]]] = field(default_factory=list)
    mapping: Dict[str, str] = field(default_factory=dict)
    entity_counts: Dict[str, int] = field(default_factory=dict)
    image_findings: Dict[str, int] = field(default_factory=dict)
    rewrite_counts: Dict[str, int] = field(default_factory=dict)
    defined_terms_learned: int = 0
    seconds: float = 0.0
    document_text: str = field(default="", repr=False)
    policy: Optional[object] = field(default=None, repr=False)

    @property
    def total_replacements(self) -> int:
        return sum(self.rewrite_counts.values())


# Backwards compatibility alias
RedactionOutcome = SanitizationResult


class SanitizationEngine:
    """End-to-end Microsoft Word (.docx) sanitization processor."""

    ANALYZER_CONFIDENCE_THRESHOLD = 0.35

    def __init__(
        self,
        analyzer=None,
        use_gliner: bool = True,
        redact_images: bool = True,
        redact_logos: bool = True,
    ) -> None:
        self._analyzer = analyzer or build_text_analyzer(enable_zero_shot_ner=use_gliner)
        self._redact_images = redact_images
        self._redact_logos = redact_logos
        self._last_image_counts: Dict[str, int] = {}

    def process(
        self,
        source_file: Union[str, Path],
        destination_file: Union[str, Path],
    ) -> SanitizationResult:
        """Execute complete sanitization on input document and write sanitized copy."""
        start_time = time.time()
        src_path = Path(source_file)
        dest_path = Path(destination_file)
        result = SanitizationResult(str(src_path), str(dest_path))

        # 1. Parse document text and field codes
        paragraphs = read_paragraph_list(src_path)
        field_codes = extract_field_instructions(src_path)
        full_text = consolidate_document_text(paragraphs + field_codes)
        result.document_text = full_text
        logger.info("Parsed %d paragraphs, %d field codes (%d chars)", len(paragraphs), len(field_codes), len(full_text))

        # 2. Learn domain vocabulary from glossary tables and prose
        policy = SanitizationPolicy().learn_from(paragraphs, extract_table_cell_matrix(src_path))
        policy.structural_headings = {
            full_text[s:e].strip().upper()
            for s, e in self._locate_structural_heading_spans(full_text)
        }
        result.defined_terms_learned = len(policy.defined_terms)
        logger.info("Learned %d defined glossary terms", result.defined_terms_learned)

        # 3. Detect candidate entities via Presidio + zero-shot NER + direct regex sweeps
        raw_candidates = self._detect_entities(full_text) + self._sweep_unambiguous_patterns(full_text)
        logger.info("Analyzer produced %d raw entity spans", len(raw_candidates))

        # 4. Filter candidate spans through policy engine
        approved_spans: List[ExtractedEntitySpan] = []
        suppressed_spans: List[ExtractedEntitySpan] = []
        for candidate in raw_candidates:
            lookback_context = full_text[max(0, candidate.start - 40):candidate.start]
            if policy.should_redact(candidate.entity_type, candidate.text, lookback_context):
                approved_spans.append(candidate)
            else:
                suppressed_spans.append(candidate)

        result.suppressed = [
            (span, policy.explain_suppression(span.entity_type, span.text))
            for span in suppressed_spans
        ]

        # 5. Coalesce address components
        non_overlapping_spans = self._resolve_overlapping_spans(approved_spans)
        coalesced_spans = self._coalesce_address_blocks(non_overlapping_spans, full_text)

        # 6. Post-coalescing validation (bare place & prose filtering)
        retained_spans: List[ExtractedEntitySpan] = []
        for span in coalesced_spans:
            if policy.is_bare_place(span.entity_type, span.text):
                result.suppressed.append((span, ["bare geographic location without doorstep address"]))
            elif (
                span.entity_type not in _STRUCTURED_IDENTIFIER_TYPES
                and policy.is_prose_phrase("ORGANIZATION", span.text)
            ):
                result.suppressed.append((span, ["prose sentence fragment"]))
            else:
                retained_spans.append(span)

        # 7. Collapse variants to canonical forms
        canonical_map = self._collapse_entity_variants(retained_spans)

        # 8. Allocate deterministic surrogates via vault
        vault = SurrogateVault()
        for span in retained_spans:
            result.detections.append(span)
            canonical_target = canonical_map.get(
                (span.entity_type, self._normalize_token(span.text)), span.text
            )
            vault.get_or_create(span.entity_type, canonical_target)
            vault.register_alias(span.text, canonical_target)
            result.entity_counts[span.entity_type] = result.entity_counts.get(span.entity_type, 0) + 1

        # Register web domain aliases
        for span in retained_spans:
            if span.entity_type in ("WEB_ADDRESS", "URL"):
                host = self._extract_domain_root(span.text)
                if host:
                    vault.register_alias(host, span.text)
                    vault.register_alias(f"www.{host}", span.text)

        # Register glossary company aliases
        for short_alias, full_name in policy.entity_aliases.items():
            vault.register_alias(short_alias, full_name)

        result.mapping = vault.mapping
        logger.info("%d entities retained, %d suppressed, %d distinct surrogates",
                    len(result.detections), len(result.suppressed), len(vault))

        # 9. Sanitize embedded raster media
        media_replacements = self._process_media_parts(src_path, policy) if self._redact_images else {}
        result.image_findings = dict(self._last_image_counts)
        result.policy = policy

        # 10. Compose sanitized .docx package
        composer = DocxComposer(result.mapping)
        stats = composer.compose(src_path, dest_path, media_replacements)
        result.rewrite_counts = stats.summary()
        result.seconds = time.time() - start_time
        logger.info("Rewrote %d spans in %.1fs", result.total_replacements, result.seconds)
        return result

    # Backwards compatibility alias
    run = process

    # -----------------------------------------------------------------------
    # Entity Extraction Pipeline Steps
    # -----------------------------------------------------------------------

    def _detect_entities(self, text: str) -> List[ExtractedEntitySpan]:
        detections = self._run_analyzer_pass(text, text)
        # Scan uppercase regions with title-casing truecase pass
        for win_start, win_end in self._locate_shouted_windows(text):
            window_slice = text[win_start:win_end]
            re_cased_slice = self._apply_truecase(window_slice)
            for d in self._run_analyzer_pass(re_cased_slice, window_slice):
                d.start += win_start
                d.end += win_start
                detections.append(d)
        return detections

    _UPPERCASE_RUN_REGEX = re.compile(r"\b[A-Z][A-Z&.'\-]*(?:\s+[A-Z][A-Z&.'\-]*){2,}\b")
    _SHOUT_WINDOW_MARGIN = 2000

    @classmethod
    def _locate_shouted_windows(cls, text: str) -> List[Tuple[int, int]]:
        intervals: List[Tuple[int, int]] = []
        for match in cls._UPPERCASE_RUN_REGEX.finditer(text):
            start = max(0, match.start() - cls._SHOUT_WINDOW_MARGIN)
            end = min(len(text), match.end() + cls._SHOUT_WINDOW_MARGIN)
            if intervals and start <= intervals[-1][1]:
                intervals[-1] = (intervals[-1][0], max(intervals[-1][1], end))
            else:
                intervals.append((start, end))
        return intervals

    def _run_analyzer_pass(self, text_to_analyze: str, reference_text: str) -> List[ExtractedEntitySpan]:
        if self._analyzer is None:
            return []
        try:
            results = self._analyzer.analyze(
                text=text_to_analyze,
                language="en",
                entities=SUPPORTED_ENTITY_TYPES,
                score_threshold=self.ANALYZER_CONFIDENCE_THRESHOLD,
            )
            return [
                ExtractedEntitySpan(
                    entity_type=r.entity_type,
                    start=r.start,
                    end=r.end,
                    score=r.score,
                    text=reference_text[r.start:r.end],
                )
                for r in results
            ]
        except Exception as exc:
            logger.debug("Analyzer pass error: %s", exc)
            return []

    _TOC_TRAILING_NUM_REGEX = re.compile(r"(?<=[A-Za-z])\d{1,3}\s*$")

    @classmethod
    def _locate_structural_heading_spans(cls, text: str) -> List[Tuple[int, int]]:
        lines_info: List[Tuple[int, int, str, bool]] = []
        offset = 0
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped and stripped == stripped.upper() and any(c.isalpha() for c in stripped):
                key = cls._TOC_TRAILING_NUM_REGEX.sub("", stripped).strip()
                if key:
                    lines_info.append((offset, offset + len(line), key, key != stripped))
            offset += len(line) + 1

        repetition_tracker = Counter(k for _, _, k, _ in lines_info)
        return [
            (s, e)
            for s, e, k, paginated in lines_info
            if paginated or repetition_tracker[k] > 1
        ]

    @classmethod
    def _apply_truecase(cls, text: str) -> str:
        heading_skips = cls._locate_structural_heading_spans(text)

        def recase_token(match: re.Match[str]) -> str:
            if any(match.start() < h_end and h_start < match.end() for h_start, h_end in heading_skips):
                return match.group(0)
            return match.group(0).title()

        return cls._UPPERCASE_RUN_REGEX.sub(recase_token, text)

    # -----------------------------------------------------------------------
    # Direct Pattern Sweeps (E-Mail, Web Addresses, Verified IDs, Phone & Context)
    # -----------------------------------------------------------------------

    _DIRECT_EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\s?\.\s?[A-Za-z]{2,}\b")
    _DIRECT_URL_REGEX = re.compile(
        r"\b(?:https?://|www\s?\.\s?)[A-Za-z0-9.\-]+\s?\.\s?[A-Za-z]{2,}(?:/[^\s,;)\]]*)?"
    )
    _DIRECT_PHONE_REGEX = re.compile(
        r"(?:\+91[\s\-]?)?[6-9]\d{4}[\s\-]?\d{5}\b|\b0\d{2,4}[\s\-]?\d{6,8}\b"
    )

    _CONTEXTUAL_NAME_PATTERNS = [
        re.compile(r"(?:Contact\s+Person|Company\s+Secretary|Prepared\s+by|Director|Promoter(?:\s+Details?)?)\s*[:\-]?\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})"),
        re.compile(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\s+(?:is\s+the\s+(?:designated\s+)?director|signed\s+the|holds\s+\d+)"),
        re.compile(r"(?:appointed|confirmed|nominated|elected|signed\s+by|executed\s+by)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})"),
    ]

    @classmethod
    def _sweep_unambiguous_patterns(cls, text: str) -> List[ExtractedEntitySpan]:
        from .analyzers.pattern_recognizers import BirthDateEntityRecognizer, RECOGNIZER_DEFINITIONS

        found: List[ExtractedEntitySpan] = []

        # 1. Emails & URLs
        for reg, cat in ((cls._DIRECT_EMAIL_REGEX, "EMAIL_ADDRESS"), (cls._DIRECT_URL_REGEX, "WEB_ADDRESS")):
            for m in reg.finditer(text):
                found.append(
                    ExtractedEntitySpan(
                        entity_type=cat,
                        start=m.start(),
                        end=m.end(),
                        score=1.0,
                        text=m.group(0),
                    )
                )

        # 2. Phone numbers
        for m in cls._DIRECT_PHONE_REGEX.finditer(text):
            found.append(
                ExtractedEntitySpan(
                    entity_type="PHONE_NUMBER",
                    start=m.start(),
                    end=m.end(),
                    score=0.9,
                    text=m.group(0),
                )
            )

        # 3. Verified statutory and financial identifiers
        for spec in RECOGNIZER_DEFINITIONS:
            for _, regex_str, base_score in spec.patterns:
                pat = re.compile(regex_str)
                for m in pat.finditer(text):
                    match_str = m.group(0)
                    if spec.verifier_fn is None or spec.verifier_fn(match_str):
                        found.append(
                            ExtractedEntitySpan(
                                entity_type=spec.entity_name,
                                start=m.start(),
                                end=m.end(),
                                score=1.0 if spec.verifier_fn else base_score,
                                text=match_str,
                            )
                        )

        # 4. Context-aware Date of Birth
        dob_rec = BirthDateEntityRecognizer()
        for dob_res in dob_rec.analyze(text):
            found.append(
                ExtractedEntitySpan(
                    entity_type=dob_res.entity_type,
                    start=dob_res.start,
                    end=dob_res.end,
                    score=dob_res.score,
                    text=text[dob_res.start:dob_res.end],
                )
            )

        # 5. Contextual entity cues for names
        for cue_regex in cls._CONTEXTUAL_NAME_PATTERNS:
            for match in cue_regex.finditer(text):
                captured = match.group(1)
                cap_start = match.start(1)
                cap_end = match.end(1)
                found.append(
                    ExtractedEntitySpan(
                        entity_type="PERSON",
                        start=cap_start,
                        end=cap_end,
                        score=0.90,
                        text=captured,
                    )
                )

        return found

    # -----------------------------------------------------------------------
    # Address Coalescing and Spatial Heuristics
    # -----------------------------------------------------------------------

    _POSTAL_PIN_REGEX = re.compile(r"\b\d{3}\s?\d{3}\b")
    _ADDRESS_PREFIX_REGEX = re.compile(
        r"(?:registered|corporate|branch|head)\s+office\s*[:\-]|address\s*[:\-]",
        re.IGNORECASE,
    )
    _MAX_ADDRESS_GAP = 25
    _MAX_MERGED_ADDRESS_LEN = 180
    _ADDRESS_JOINER_PATTERN = re.compile(r"^[^.;!?]{0,25}$")
    _ADDRESS_TERMINAL_KEYWORDS = re.compile(
        r"\b(?:telephone|tel|phone|fax|e-?mail|website|contact|cin|sebi|"
        r"registration|investor|grievance)\b",
        re.IGNORECASE,
    )

    @classmethod
    def _coalesce_address_blocks(cls, detections: List[ExtractedEntitySpan], text: str) -> List[ExtractedEntitySpan]:
        if not detections:
            return detections

        merged_list: List[ExtractedEntitySpan] = []
        cluster: List[ExtractedEntitySpan] = []

        def flush_cluster():
            if not cluster:
                return
            if len(cluster) == 1:
                merged_list.append(cluster[0])
            else:
                c_start, c_end = cluster[0].start, cluster[-1].end
                merged_list.append(
                    ExtractedEntitySpan(
                        entity_type="LOCATION",
                        start=c_start,
                        end=c_end,
                        score=max(d.score for d in cluster),
                        text=text[c_start:c_end],
                    )
                )
            cluster.clear()

        for det in detections:
            if det.entity_type in _STRUCTURED_IDENTIFIER_TYPES:
                flush_cluster()
                merged_list.append(det)
                continue

            if cluster:
                prev = cluster[-1]
                between_chars = text[prev.end:det.start]
                is_joinable = (
                    (det.start - prev.end <= cls._MAX_ADDRESS_GAP)
                    and (det.end - cluster[0].start <= cls._MAX_MERGED_ADDRESS_LEN)
                    and ("\n" not in between_chars)
                    and cls._ADDRESS_JOINER_PATTERN.match(between_chars)
                    and not cls._ADDRESS_TERMINAL_KEYWORDS.search(between_chars)
                    and cls._is_in_address_milieu(text, cluster[0].start, det.end)
                )
                if is_joinable:
                    cluster.append(det)
                    continue
                flush_cluster()
            cluster.append(det)

        flush_cluster()
        return merged_list

    @classmethod
    def _is_in_address_milieu(cls, text: str, start: int, end: int) -> bool:
        slice_window = text[start:end]
        if cls._POSTAL_PIN_REGEX.search(slice_window):
            return True
        leading_text = text[max(0, start - 60):start]
        return bool(cls._ADDRESS_PREFIX_REGEX.search(leading_text))

    # -----------------------------------------------------------------------
    # Canonicalization & Overlap Resolution
    # -----------------------------------------------------------------------

    @staticmethod
    def _normalize_token(text: str) -> str:
        return " ".join(text.split()).lower()

    @classmethod
    def _collapse_entity_variants(cls, detections: List[ExtractedEntitySpan]) -> Dict[Tuple[str, str], str]:
        by_category: Dict[str, set] = {}
        for d in detections:
            by_category.setdefault(d.entity_type, set()).add(cls._normalize_token(d.text))

        canonical_records: Dict[Tuple[str, str], str] = {}
        for category, terms in by_category.items():
            ordered_terms = sorted(terms, key=len, reverse=True)
            for short_term in ordered_terms:
                for long_term in ordered_terms:
                    if len(long_term) <= len(short_term):
                        continue
                    if f" {short_term} " in f" {long_term} ":
                        canonical_records[(category, short_term)] = long_term
                        break
        return canonical_records

    @staticmethod
    def _resolve_overlapping_spans(detections: List[ExtractedEntitySpan]) -> List[ExtractedEntitySpan]:
        ordered = sorted(
            detections,
            key=lambda d: (
                0 if d.entity_type in _STRUCTURED_IDENTIFIER_TYPES else 1,
                -(d.end - d.start),
                -d.score,
            ),
        )
        kept_spans: List[ExtractedEntitySpan] = []
        for candidate in ordered:
            if any(candidate.start < k.end and candidate.end > k.start for k in kept_spans):
                continue
            kept_spans.append(candidate)
        return sorted(kept_spans, key=lambda d: d.start)

    _DOMAIN_ROOT_REGEX = re.compile(r"(?:https?://)?(?:www\.)?([a-z0-9][a-z0-9.\-]*\.[a-z]{2,})", re.IGNORECASE)

    @classmethod
    def _extract_domain_root(cls, raw_url: str) -> str:
        cleaned = re.sub(r"\s+", "", raw_url)
        match = cls._DOMAIN_ROOT_REGEX.search(cleaned)
        return match.group(1).rstrip("./").lower() if match else ""

    # -----------------------------------------------------------------------
    # Media Sanitization Subroutine
    # -----------------------------------------------------------------------

    def _process_media_parts(self, source_path: Path, policy: SanitizationPolicy) -> Dict[str, bytes]:
        sanitizer = MediaSanitizer(text_analyzer=self._analyzer, policy_engine=policy)
        replacement_parts: Dict[str, bytes] = {}
        image_stat_counts: Dict[str, int] = {}

        for media_name, raw_bytes in read_embedded_media(source_path):
            outcome = sanitizer.process_image(media_name, raw_bytes)
            if outcome.redacted and outcome.sanitized_bytes:
                replacement_parts[media_name] = outcome.sanitized_bytes
                image_stat_counts[media_name] = len(outcome.findings)
                logger.info("Sanitized %d features in image %s", len(outcome.findings), media_name)
            elif self._redact_logos and self._is_potential_brand_mark(raw_bytes):
                replacement_parts[media_name] = create_blank_image_replacement(raw_bytes)
                image_stat_counts[media_name] = 1
                logger.info("Replaced potential brand logo: %s", media_name)

        self._last_image_counts = image_stat_counts
        return replacement_parts

    @staticmethod
    def _is_potential_brand_mark(raw_bytes: bytes, max_pixel_area: int = 400_000) -> bool:
        try:
            from io import BytesIO
            from PIL import Image

            with Image.open(BytesIO(raw_bytes)) as img:
                width, height = img.size
            return (width * height) <= max_pixel_area
        except Exception:
            return False


# Compatibility alias
RedactionPipeline = SanitizationEngine

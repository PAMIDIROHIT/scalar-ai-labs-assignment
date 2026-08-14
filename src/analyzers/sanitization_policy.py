"""
Sanitization Policy and Heuristic Decision Engine.

Authored by Rohit.

Governs precision filtering to prevent over-redaction:
1. Public institutions, statutory authorities, regulators, and exchanges are preserved.
2. Document-specific vocabulary is parsed from "Term | Description" tables at runtime.
3. Common uncapitalized terminology harvested from prose is protected.
4. Field captions, non-PII transaction numbers (Order/Ticket numbers), and bare geographic
   names without doorstep addresses are filtered out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set

__author__ = "Rohit"
__all__ = ["SanitizationPolicy", "PUBLIC_ENTITIES"]

# Regulators, governmental departments, depositories, and financial exchanges
PUBLIC_ENTITIES: Set[str] = {
    # Statutory Regulators & Departments
    "sebi", "securities and exchange board of india", "rbi", "reserve bank of india",
    "irdai", "irda", "pfrda", "mca", "ministry of corporate affairs",
    "roc", "registrar of companies", "cci", "competition commission of india",
    "dgft", "director general of foreign trade",
    "directorate general of foreign trade",
    "npci", "national payments corporation of india", "income tax department",
    "uidai", "unique identification authority of india", "government of india",
    # Stock Exchanges & Depository Services
    "bse", "bse limited", "nse", "nse limited",
    "national stock exchange", "national stock exchange of india",
    "national stock exchange of india limited",
    "nsdl", "cdsl", "national securities depository limited",
    "central depository services", "central depository services (india) limited",
    # Public Utility & Power Authorities
    "seci", "solar energy corporation of india",
    "solar energy corporation of india limited",
    "cea", "central electricity authority",
    "cerc", "central electricity regulatory commission",
    # Statutory Acts & Accounting Frameworks
    "icdr", "sebi icdr regulations", "companies act", "sebi listing regulations",
    "fema", "sebi act", "depositories act", "income tax act",
    "ind as", "indian accounting standard", "indian accounting standards",
    "companies (indian accounting standards) rules",
}

LANGUAGE_IDENTIFIERS: Set[str] = {
    "english", "hindi", "marathi", "gujarati", "bengali", "tamil", "telugu",
    "kannada", "malayalam", "punjabi", "odia", "oriya", "assamese", "urdu",
    "sanskrit", "konkani", "manipuri", "nepali", "sindhi", "kashmiri",
    "maithili", "santhali", "bodo", "dogri",
}

_TRANSACTION_PREFIX_REGEX = re.compile(
    r"\b(?:order|ticket|invoice|folio|receipt|challan|acknowledgement|"
    r"application|transaction|reference|docket|case|batch|serial)\s*"
    r"(?:no\.?|number|id|#)?\s*[:\-]?\s*$",
    re.IGNORECASE,
)

_NUMERIC_CODE_REGEX = re.compile(r"^[A-Z]{0,3}[\d][\d/\-]{2,}[A-Z]?$", re.IGNORECASE)

_FIELD_CAPTION_TOKENS: Set[str] = {
    "telephone", "tel", "phone", "mobile", "fax", "email", "e", "mail",
    "website", "web", "url", "address", "name", "contact", "person",
    "designation", "title", "office", "registered", "corporate", "branch",
    "number", "no", "id", "code", "date", "details", "particulars",
    "investor", "grievance", "compliance", "officer", "secretary",
    "weighted", "average", "cost", "total", "amount", "value", "price",
    "sr", "s", "description", "term", "type", "category", "status",
    "offer", "size", "risks", "relation", "period", "closes", "opens",
    "bid", "issue", "general", "information", "table", "contents", "section",
    "part", "annexure", "schedule", "note", "notes", "summary", "overview",
    "our", "the", "and", "for", "of", "to", "in", "on", "at", "by",
    "aadhaar", "aadhar", "pan", "gstin", "gst", "ifsc", "passport", "voter",
    "din", "cin", "isin", "uid", "epic", "tan",
}

_DIGIT_MANDATED_TYPES: Set[str] = {
    "PHONE_NUMBER", "IN_MOBILE", "IN_AADHAAR", "IN_PAN", "IN_GSTIN",
    "IN_PASSPORT", "IN_VOTER_ID", "CREDIT_CARD", "IP_ADDRESS", "IBAN_CODE",
    "DATE_OF_BIRTH", "BANK_ACCOUNT", "CORPORATE_ID",
}

_STRUCTURAL_PARTICLES: Set[str] = {
    "the", "and", "for", "with", "from", "that", "this", "our", "its", "their",
    "all", "any", "such", "been", "have", "has", "are", "was", "were", "will",
    "shall", "may", "not", "under", "over", "into", "onto", "upon", "per",
}

_COMMON_NOUN_STOPLIST: Set[str] = {
    "bank", "company", "board", "trust", "limited", "private limited", "group",
    "corporation", "authority", "government", "department", "office", "branch",
    "india", "indian", "state", "city", "town", "village", "district",
    "the company", "our company", "the board", "the bank", "issuer",
    "promoter", "promoters", "director", "directors", "auditor", "auditors",
    "shareholder", "shareholders", "investor", "investors", "member", "members",
}

_GLOSSARY_TITLE_REGEX = re.compile(
    r"^\s*(?:section\s+[ivx]+\s*[:\-]?\s*)?"
    r"(?:definitions?(?:\s+and\s+abbreviations?)?|abbreviations?|glossary)\s*$",
    re.IGNORECASE,
)

_INLINE_DEFINITION_REGEX = re.compile(
    r"^\s*(?P<term>[^\n|]{2,80}?)\s*(?:\||\s{2,}|\s+means\s+|\s+shall\s+mean\s+|:)\s*\S",
    re.IGNORECASE,
)

_PROSE_GRAMMAR_PATTERN = re.compile(
    r"^(?:the|this|these|those|our|its|their|all|any|such|details|summary)\b"
    r"|\b(?:of|for|in|to|on|with|from|under|and)\s+the\b",
    re.IGNORECASE,
)

_PASCAL_SPLITTER = re.compile(r"(?<=[a-z])(?=[A-Z])")
_WORD_TOKENIZER = re.compile(r"[A-Za-z][A-Za-z'&.\-]*")


def _unmerge_camel_case(input_text: str) -> str:
    """Transform 'BookRunningLeadManagers' -> 'Book Running Lead Managers'."""
    return _PASCAL_SPLITTER.sub(" ", input_text)


@dataclass
class SanitizationPolicy:
    """Core policy engine enforcing privacy rules and suppression heuristics."""

    defined_terms: Set[str] = field(default_factory=set)
    entity_aliases: Dict[str, str] = field(default_factory=dict)
    uncapitalized_vocab: Set[str] = field(default_factory=set, repr=False)
    structural_headings: Set[str] = field(default_factory=set, repr=False)
    reference_expansions: Set[str] = field(default_factory=set, repr=False)
    _term_token_cache: Optional[Set[str]] = field(default=None, repr=False)
    _sorted_defined_terms: Optional[List[str]] = field(default=None, repr=False)

    mandatory_redaction_types: Set[str] = field(
        default_factory=lambda: {
            "IN_AADHAAR", "IN_PAN", "IN_GSTIN", "IN_PASSPORT", "IN_VOTER_ID",
            "CREDIT_CARD", "EMAIL_ADDRESS", "PHONE_NUMBER", "IN_MOBILE",
            "DATE_OF_BIRTH", "IP_ADDRESS", "IBAN_CODE",
        }
    )

    # -----------------------------------------------------------------------
    # Document Vocabulary Harvesting
    # -----------------------------------------------------------------------

    def learn_from(
        self,
        paragraphs: Sequence[str],
        table_rows: Optional[Iterable[Sequence[str]]] = None,
    ) -> "SanitizationPolicy":
        """Learn document glossary terms, aliases, and uncapitalized vocabulary."""
        matrix = list(table_rows) if table_rows is not None else []
        if matrix:
            self._mine_glossary_tables(matrix)
        self._mine_glossary_prose(paragraphs)
        self._mine_uncapitalized_phrases(
            list(paragraphs) + [" ".join(row_cells) for row_cells in matrix]
        )
        return self

    _MAX_PHRASE_WINDOW = 6

    def _mine_uncapitalized_phrases(self, document_lines: Sequence[str]) -> None:
        window_size = self._MAX_PHRASE_WINDOW
        for line in document_lines:
            tokens = _WORD_TOKENIZER.findall(line)
            for idx, token in enumerate(tokens):
                if not token[0].islower():
                    continue
                composed = token.lower()
                self.uncapitalized_vocab.add(composed)
                for next_token in tokens[idx + 1:idx + window_size]:
                    composed = f"{composed} {next_token.lower()}"
                    self.uncapitalized_vocab.add(composed)

    def occurs_uncapitalised(self, span_text: str) -> bool:
        """True if the document writes this exact phrase in lowercase elsewhere."""
        words = _WORD_TOKENIZER.findall(span_text)
        if not words or len(words) > self._MAX_PHRASE_WINDOW:
            return False
        return " ".join(w.lower() for w in words) in self.uncapitalized_vocab

    def _mine_glossary_tables(self, table_rows: Iterable[Sequence[str]]) -> None:
        in_glossary_section = False
        for cells in table_rows:
            if len(cells) < 2:
                continue
            col1, col2 = cells[0].strip(), cells[1].strip()

            if col1.lower() == "term" and col2.lower().startswith("description"):
                in_glossary_section = True
                continue
            if col1.lower() in ("particulars", "sr. no.", "s. no.", "name"):
                in_glossary_section = False
            if not in_glossary_section:
                continue

            cleaned_term = col1.strip(" \t\"'“”‘’.,;:")
            if self._is_corporate_entity_definition(col2):
                if 1 < len(cleaned_term) <= 80 and self._is_valid_abbreviation(cleaned_term, col2):
                    self.entity_aliases[cleaned_term] = " ".join(col2.split())
                continue

            if 1 < len(cleaned_term) <= 80 and (len(col2) >= 25 or len(cleaned_term) <= 40):
                self.defined_terms.add(cleaned_term.lower())
                for segment in re.split(r"\s*/\s*|\s+or\s+", cleaned_term):
                    seg_clean = segment.strip(" \t\"'“”‘’.,;:")
                    if 1 < len(seg_clean) <= 80:
                        self.defined_terms.add(seg_clean.lower())
                        unmerged = _unmerge_camel_case(seg_clean)
                        if unmerged != seg_clean:
                            self.defined_terms.add(unmerged.lower())

                if self._is_technical_expansion(col2):
                    self.defined_terms.add(col2.lower())
                if self._is_acronym_definition(cleaned_term, col2):
                    self.reference_expansions.add(" ".join(col2.lower().split()))

    _ACRONYM_HEAD = re.compile(r"^[A-Z][A-Z0-9&./\-]{1,11}$")
    _INSTITUTIONAL_MARKER = re.compile(
        r"\b(?:bank|limited|ltd|llp|corporation|incorporated|inc"
        r"|company|holdings|trust|& co)\b|\bp(?:riva)?t[ve]?\.?\s+l(?:imi)?t[ed]*\b",
        re.IGNORECASE,
    )

    def _is_acronym_definition(self, acronym: str, expansion: str) -> bool:
        normalized_expansion = " ".join(expansion.split())
        if not normalized_expansion or not self._ACRONYM_HEAD.match(acronym.strip()):
            return False
        return not self._INSTITUTIONAL_MARKER.search(normalized_expansion)

    def is_reference_vocabulary(self, candidate_text: str) -> bool:
        norm = " ".join(candidate_text.lower().split()).strip(" .,;:\"'“”‘’()")
        if len(norm) < 3 or not self.reference_expansions:
            return False
        return any(
            norm == ref or norm in ref
            for ref in self.reference_expansions
        )

    def _is_technical_expansion(self, description: str) -> bool:
        cleaned = " ".join(description.split())
        if not cleaned or not cleaned[:1].isupper():
            return False
        if self._is_corporate_entity_definition(cleaned):
            return False
        if self._INSTITUTIONAL_MARKER.search(cleaned):
            return False
        return len(cleaned.split()) <= 8 and len(cleaned) <= 70

    _ORG_SUFFIX_REGEX = re.compile(
        r"\b(?:bank|limited|ltd|llp|corporation|incorporated|inc|& co)\b",
        re.IGNORECASE,
    )

    _NAMED_ENTITY_REGEX = re.compile(
        r"^[A-Z][\w&.,'’\- ]{2,70}\b"
        r"(?:Limited|Ltd\.?|LLP|Private Limited|Pvt\.? Ltd\.?|Inc\.?|Corporation|"
        r"Bank|Securities|Trust|Associates|& Co\.?)\s*$"
    )

    _GENERIC_COMPANY_WORDS = frozenset({
        "limited", "ltd", "private", "pvt", "llp", "inc", "company", "corporation",
        "corp", "group", "holdings", "india", "indian", "bank", "trust", "the",
        "and", "of", "services", "solutions", "enterprises", "industries",
        "international", "national", "capital", "securities", "finance",
        "financial", "promoter", "promoters", "corporate", "our", "wealth",
        "management",
    })

    def _is_valid_abbreviation(self, short_token: str, full_name: str) -> bool:
        def extract_distinctive(val: str) -> Set[str]:
            return {
                w for w in re.findall(r"[a-z]+", val.lower())
                if len(w) >= 4 and w not in self._GENERIC_COMPANY_WORDS
            }

        short_dist = extract_distinctive(short_token)
        if not short_dist:
            letters_only = re.sub(r"[^A-Za-z]", "", short_token)
            if 2 <= len(letters_only) <= 6 and short_token.isupper():
                initials = "".join(w[0] for w in re.findall(r"[A-Za-z]+", full_name))
                return letters_only.upper() in initials.upper()
            return False
        return bool(short_dist & extract_distinctive(full_name))

    def _is_corporate_entity_definition(self, definition_text: str) -> bool:
        normalized = " ".join(definition_text.split())
        if len(normalized.split()) > 10:
            return False
        return bool(self._NAMED_ENTITY_REGEX.match(normalized))

    def _mine_glossary_prose(self, paragraphs: Sequence[str]) -> None:
        inside_glossary = False
        for raw_para in paragraphs:
            line_str = raw_para.strip()
            if not line_str:
                continue
            if _GLOSSARY_TITLE_REGEX.match(line_str):
                inside_glossary = True
                continue
            if inside_glossary:
                if line_str.isupper() and len(line_str) < 80 and not _INLINE_DEFINITION_REGEX.match(line_str):
                    inside_glossary = False
                    continue
                match = _INLINE_DEFINITION_REGEX.match(line_str)
                if match:
                    extracted_term = match.group("term").strip(" \t\"'“”‘’.,;")
                    if 1 < len(extracted_term) <= 80:
                        self.defined_terms.add(extracted_term.lower())

    # -----------------------------------------------------------------------
    # Decision Engine Evaluation
    # -----------------------------------------------------------------------

    _ARTICLES_PATTERN = re.compile(r"^(?:the|our|its|their|a|an)\s+", re.IGNORECASE)

    @classmethod
    def _strip_articles(cls, raw_span: str) -> str:
        cleaned = " ".join(raw_span.split()).lower().strip(".,;:'\"()“”‘’")
        return cls._ARTICLES_PATTERN.sub("", cleaned).strip()

    def is_generic_corporate_shell(self, span_text: str) -> bool:
        tokens = [w for w in re.findall(r"[a-z]+", span_text.lower()) if len(w) >= 3]
        return bool(tokens) and all(w in self._GENERIC_COMPANY_WORDS for w in tokens)

    def completes_public_body(self, span_text: str, preceding_context: str) -> bool:
        candidate_norm = self._strip_articles(span_text)
        if not candidate_norm:
            return False
        tail_norm = self._strip_articles(f"{preceding_context[-80:]}{span_text}")
        return any(
            tail_norm.endswith(target) and target.endswith(candidate_norm) and target != candidate_norm
            for target in PUBLIC_ENTITIES
        )

    def is_public_body(self, span_text: str) -> bool:
        norm = self._strip_articles(span_text)
        if norm in PUBLIC_ENTITIES:
            return True
        return any(
            re.search(rf"(?<![a-z0-9]){re.escape(target)}(?![a-z0-9])", norm)
            for target in PUBLIC_ENTITIES
            if len(target) > 4
        )

    def is_defined_term(self, span_text: str) -> bool:
        norm = self._strip_articles(span_text)
        stem = norm[:-1] if norm.endswith("s") else norm
        variants = {
            norm,
            norm.rstrip("()s"),
            f"{norm}s",
            f"{norm}(s)",
            norm.replace("(s)", ""),
            norm.replace("(s)", "s"),
            stem,
            f"{stem}(s)",
        }
        if any(v in self.defined_terms for v in variants if v):
            return True
        return self._is_defined_term_fragment(norm)

    def _is_defined_term_fragment(self, normalized_span: str) -> bool:
        if len(normalized_span) < 4 or " " not in normalized_span:
            return normalized_span in self._glossary_term_words
        return any(
            f" {normalized_span} " in f" {defined} "
            for defined in self.defined_terms
            if len(defined) > len(normalized_span)
        )

    @property
    def _glossary_term_words(self) -> Set[str]:
        if self._term_token_cache is None:
            self._term_token_cache = {
                token
                for defined in self.defined_terms
                for token in re.split(r"[/\s]+", defined)
                if len(token) > 2
            }
        return self._term_token_cache

    def _validates_shape(self, category: str, text: str) -> bool:
        if category in _DIGIT_MANDATED_TYPES:
            return any(ch.isdigit() for ch in text)
        if category == "EMAIL_ADDRESS":
            return "@" in text
        if category in ("URL", "WEB_ADDRESS"):
            return "." in text and len(text.split()) <= 4
        if category == "IN_IFSC":
            return len(text.split()) == 1 and any(ch.isdigit() for ch in text)
        return True

    def is_field_label(self, span_text: str) -> bool:
        norm = self._strip_articles(span_text)
        if len(norm.split()) > 4:
            return False
        tokens = [w for w in re.findall(r"[a-z]+", norm) if w]
        if not tokens:
            return False
        return all(w in _FIELD_CAPTION_TOKENS for w in tokens)

    def is_vocabulary_phrase(self, span_text: str) -> bool:
        if not self.defined_terms:
            return False
        norm = self._strip_articles(span_text)
        if len(norm.split()) < 2:
            return False
        if self._ORG_SUFFIX_REGEX.search(norm):
            return False

        remainder = f" {norm.replace('/', ' ')} "
        for defined in self._glossary_terms_ordered_length:
            if f" {defined} " in remainder:
                remainder = remainder.replace(f" {defined} ", " ")

        leftover_words = [
            w for w in re.findall(r"[a-z]+", remainder)
            if len(w) > 2
            and w not in _STRUCTURAL_PARTICLES
            and w not in self._glossary_term_words
        ]
        return not leftover_words

    @property
    def _glossary_terms_ordered_length(self) -> List[str]:
        if self._sorted_defined_terms is None:
            self._sorted_defined_terms = sorted(self.defined_terms, key=len, reverse=True)
        return self._sorted_defined_terms

    _PROSE_LOWERCASE_THRESHOLD = 0.34

    def is_prose_phrase(self, entity_type: str, text: str) -> bool:
        if entity_type not in ("PERSON", "ORGANIZATION", "LOCATION"):
            return False
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z'&.\-]*", text) if w]
        if len(words) < 3:
            return False
        if text.isupper():
            return bool(_PROSE_GRAMMAR_PATTERN.search(text))
        lowercase_count = sum(1 for w in words if w[0].islower())
        return (lowercase_count / len(words)) > self._PROSE_LOWERCASE_THRESHOLD

    def is_bare_place(self, entity_type: str, text: str) -> bool:
        if entity_type not in ("LOCATION", "ADDRESS"):
            return False
        candidate = text.strip()
        if any(ch.isdigit() for ch in candidate):
            return False
        return len(candidate.split()) <= 3

    def is_transaction_reference(self, text: str, preceding_context: str = "") -> bool:
        if not _NUMERIC_CODE_REGEX.match(text.strip()):
            return False
        return bool(_TRANSACTION_PREFIX_REGEX.search(preceding_context))

    def is_common_word(self, text: str) -> bool:
        return self._strip_articles(text) in _COMMON_NOUN_STOPLIST

    def is_structural_heading(self, text: str) -> bool:
        upper_text = text.strip().upper()
        if not upper_text or not self.structural_headings:
            return False
        if upper_text in self.structural_headings:
            return True
        if len(upper_text.split()) < 3:
            return False
        return any(upper_text in heading for heading in self.structural_headings)

    _WEB_HOST_REGEX = re.compile(r"(?:https?://)?(?:www\.)?([A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
    _OFFICIAL_SUFFIXES = (".gov.in", ".nic.in", ".gov", ".gov.uk")
    _OFFICIAL_QUALIFIERS = ("", "india", "indialimited", "indialtd", "ltd", "limited")

    def is_public_host(self, url_text: str) -> bool:
        match = self._WEB_HOST_REGEX.search(re.sub(r"\s+", "", url_text))
        if not match:
            return False
        host = match.group(1).rstrip("./").lower()
        if host.endswith(self._OFFICIAL_SUFFIXES):
            return True
        domain_label = host.split(".")[0]
        return any(
            f"{org_term}{qual}" == domain_label
            for org_term in PUBLIC_ENTITIES
            for qual in self._OFFICIAL_QUALIFIERS
        )

    _CROSS_STRUCTURAL_BOUNDARY = re.compile(
        r"[\n\r|]|@|https?://|\b(?:telephone|email|website|e-mail)\s*:", re.IGNORECASE
    )

    def _is_structurally_malformed(self, entity_type: str, text: str) -> bool:
        if entity_type not in ("PERSON", "ORGANIZATION", "LOCATION"):
            return False
        if self._CROSS_STRUCTURAL_BOUNDARY.search(text):
            return True
        digit_count = sum(ch.isdigit() for ch in text)
        return digit_count > (len(text) * 0.4)

    def should_redact(self, entity_type: str, text: str, preceding_context: str = "") -> bool:
        """Evaluate whether an extracted candidate represents sensitive PII."""
        clean_text = text.strip()
        if not clean_text:
            return False

        if not self._validates_shape(entity_type, clean_text):
            return False

        if entity_type in ("WEB_ADDRESS", "URL") and self.is_public_host(clean_text):
            return False

        if entity_type in self.mandatory_redaction_types:
            return True

        if len(clean_text) < 3:
            return False
        if self.is_transaction_reference(clean_text, preceding_context):
            return False
        if self._is_structurally_malformed(entity_type, clean_text):
            return False
        if self.is_field_label(clean_text):
            return False
        if self.is_vocabulary_phrase(clean_text):
            return False
        if self.is_prose_phrase(entity_type, clean_text):
            return False
        if self.is_public_body(clean_text):
            return False
        if self.completes_public_body(clean_text, preceding_context):
            return False
        if self.is_defined_term(clean_text):
            return False
        if self.is_reference_vocabulary(clean_text):
            return False
        if self._strip_articles(clean_text) in LANGUAGE_IDENTIFIERS:
            return False
        if self.is_common_word(clean_text):
            return False

        if entity_type in ("PERSON", "ORGANIZATION", "LOCATION"):
            if self.is_structural_heading(clean_text):
                return False
            if self.is_generic_corporate_shell(clean_text):
                return False
            if clean_text.islower():
                return False
            if self.occurs_uncapitalised(clean_text):
                return False

        return True

    def explain_suppression(self, entity_type: str, text: str) -> List[str]:
        """Generate human-readable rationales for why a candidate was withheld."""
        rationales: List[str] = []
        if self.is_public_body(text):
            rationales.append("public statutory entity")
        if self.is_defined_term(text):
            rationales.append("document-defined term")
        if self.is_common_word(text):
            rationales.append("common lexicon noun")
        if self.occurs_uncapitalised(text):
            rationales.append("appears uncapitalized elsewhere in document")
        return rationales

    # Compatibility alias for reporting
    reasons = explain_suppression

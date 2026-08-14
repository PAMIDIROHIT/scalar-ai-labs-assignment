"""
Zero-Shot Neural Entity Recognizer Backend (GLiNER Adapter).

Authored by Rohit.

Leverages generalized zero-shot transformer architectures to detect named entities
(names, corporate entities, physical addresses, locations) without requiring
predefined entity lists or fine-tuned model artifacts.
"""

from __future__ import annotations

import logging
from typing import Dict, Iterator, List, Optional, Sequence, Set, Tuple

try:
    from presidio_analyzer import EntityRecognizer, RecognizerResult
except ImportError:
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

logger = logging.getLogger(__name__)

__author__ = "Rohit"
__all__ = ["NeuralEntityRecognizer", "PROMPT_LABEL_MAP", "PRIMARY_MODEL_CHECKPOINT"]

PRIMARY_MODEL_CHECKPOINT = "knowledgator/gliner-pii-base-v1.0"

PROMPT_LABEL_MAP: Dict[str, str] = {
    "name": "PERSON",
    "company": "ORGANIZATION",
    "address": "LOCATION",
    "location": "LOCATION",
    "email address": "EMAIL_ADDRESS",
    "telephone number": "PHONE_NUMBER",
    "date of birth": "DATE_OF_BIRTH",
    "passport number": "IN_PASSPORT",
    "bank account number": "BANK_ACCOUNT",
    "website": "WEB_ADDRESS",
}


class NeuralEntityRecognizer(EntityRecognizer):
    """Presidio-compatible recognizer harnessing zero-shot NER models."""

    MAX_CHUNK_CAPACITY: int = 1200
    CHUNK_OVERLAP_SIZE: int = 200

    def __init__(
        self,
        model_checkpoint: str = PRIMARY_MODEL_CHECKPOINT,
        label_mappings: Optional[Dict[str, str]] = None,
        confidence_cutoff: float = 0.30,
    ) -> None:
        self._label_mappings = dict(label_mappings or PROMPT_LABEL_MAP)
        self._confidence_cutoff = confidence_cutoff
        self._model_checkpoint = model_checkpoint
        self._ner_model = None

        unique_entities = sorted(set(self._label_mappings.values()))
        super().__init__(
            supported_entities=unique_entities,
            supported_language="en",
            name="DocShieldZeroShotNER",
        )

    def load(self) -> None:
        """Load pretrained weights into memory once."""
        if self._ner_model is not None:
            return
        try:
            from gliner import GLiNER

            self._ner_model = GLiNER.from_pretrained(self._model_checkpoint)
            self._ner_model.eval()
            logger.info("Zero-Shot NER model initialized: %s", self._model_checkpoint)
        except Exception as exc:
            logger.warning(
                "Zero-Shot NER unavailable (%s). Operating in rule-based mode.",
                exc,
            )
            self._ner_model = None

    @property
    def is_operational(self) -> bool:
        return self._ner_model is not None

    def _generate_sliding_chunks(self, document_text: str) -> Iterator[Tuple[int, str]]:
        """Yield character offsets and text chunks split on natural paragraph/sentence boundaries."""
        cursor = 0
        total_len = len(document_text)
        while cursor < total_len:
            bound = min(total_len, cursor + self.MAX_CHUNK_CAPACITY)
            if bound < total_len:
                mid_point = cursor + self.MAX_CHUNK_CAPACITY // 2
                natural_break = max(
                    document_text.rfind("\n", mid_point, bound),
                    document_text.rfind(". ", mid_point, bound),
                )
                if natural_break > cursor:
                    bound = natural_break + 1
            yield cursor, document_text[cursor:bound]
            if bound >= total_len:
                break
            cursor = max(cursor + 1, bound - self.CHUNK_OVERLAP_SIZE)

    def analyze(
        self,
        text: str,
        entities: Sequence[str],
        nlp_artifacts=None,
    ) -> List[RecognizerResult]:
        """Perform zero-shot entity inference across overlapping document chunks."""
        if self._ner_model is None or not text.strip():
            return []

        prompt_labels = list(self._label_mappings.keys())
        dedup_keys: Set[Tuple[int, int, str]] = set()
        findings: List[RecognizerResult] = []

        for offset, chunk_text in self._generate_sliding_chunks(text):
            try:
                predictions = self._ner_model.predict_entities(
                    chunk_text, prompt_labels, threshold=self._confidence_cutoff
                )
            except Exception as infer_err:
                logger.debug("Chunk inference failure at offset %d: %s", offset, infer_err)
                continue

            for item in predictions:
                matched_category = self._label_mappings.get(item["label"].lower())
                if not matched_category:
                    continue

                abs_start = offset + item["start"]
                abs_end = offset + item["end"]
                signature = (abs_start, abs_end, matched_category)
                if signature in dedup_keys:
                    continue

                dedup_keys.add(signature)
                findings.append(
                    RecognizerResult(
                        entity_type=matched_category,
                        start=abs_start,
                        end=abs_end,
                        score=float(item.get("score", self._confidence_cutoff)),
                    )
                )

        return findings

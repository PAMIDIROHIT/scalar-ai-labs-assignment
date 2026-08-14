"""
Analyzer Engine Registry and Dependency Assembler.

Authored by Rohit.

Orchestrates Presidio analysis pipelines, zero-shot NER models, and verified regex
recognizers into a unified text analysis engine.
"""

from __future__ import annotations

import logging
from typing import List, Optional, Sequence

try:
    from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
    from presidio_analyzer.nlp_engine import NlpEngineProvider
except ImportError:
    AnalyzerEngine = None
    RecognizerRegistry = None
    NlpEngineProvider = None

from .ner_recognizer import PRIMARY_MODEL_CHECKPOINT, NeuralEntityRecognizer
from .pattern_recognizers import BirthDateEntityRecognizer, create_pattern_recognizers

logger = logging.getLogger(__name__)

__author__ = "Rohit"
__all__ = ["build_text_analyzer", "SUPPORTED_ENTITY_TYPES"]

SUPPORTED_ENTITY_TYPES: List[str] = [
    "PERSON", "ORGANIZATION", "LOCATION",
    "EMAIL_ADDRESS", "PHONE_NUMBER", "IN_MOBILE",
    "IN_AADHAAR", "IN_PAN", "IN_GSTIN", "IN_IFSC", "IN_PASSPORT", "IN_VOTER_ID",
    "CREDIT_CARD", "IBAN_CODE", "IP_ADDRESS", "URL",
    "CORPORATE_ID", "DATE_OF_BIRTH", "BANK_ACCOUNT", "WEB_ADDRESS",
]

_DEFAULT_SPACY_PIPELINE = "en_core_web_sm"


def build_text_analyzer(
    enable_zero_shot_ner: bool = True,
    transformer_model: Optional[str] = None,
    ner_confidence_floor: float = 0.30,
    languages: Sequence[str] = ("en",),
) -> Optional[AnalyzerEngine]:
    """
    Construct the unified Presidio text analyzer engine.
    Integrates verified pattern recognizers, birth date cues, and GLiNER zero-shot NER.
    """
    if AnalyzerEngine is None or RecognizerRegistry is None or NlpEngineProvider is None:
        logger.warning("Presidio analyzer components not installed.")
        return None

    try:
        nlp_engine = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": _DEFAULT_SPACY_PIPELINE}],
            }
        ).create_engine()
    except Exception as exc:
        logger.warning("Failed to initialize spaCy NLP engine (%s); trying fallback.", exc)
        nlp_engine = None

    registry = RecognizerRegistry()
    if nlp_engine:
        try:
            registry.load_predefined_recognizers(nlp_engine=nlp_engine, languages=list(languages))
        except Exception as exc:
            logger.warning("Error loading predefined recognizers: %s", exc)

    # Attach verified pattern recognizers
    for rec in create_pattern_recognizers():
        registry.add_recognizer(rec)
    registry.add_recognizer(BirthDateEntityRecognizer())

    # Attach neural zero-shot NER
    if enable_zero_shot_ner:
        ner_rec = NeuralEntityRecognizer(
            model_checkpoint=transformer_model or PRIMARY_MODEL_CHECKPOINT,
            confidence_cutoff=ner_confidence_floor,
        )
        ner_rec.load()
        if ner_rec.is_operational:
            registry.add_recognizer(ner_rec)
        else:
            logger.warning("Operating without zero-shot NER.")

    return AnalyzerEngine(
        nlp_engine=nlp_engine,
        registry=registry,
        supported_languages=list(languages),
    )

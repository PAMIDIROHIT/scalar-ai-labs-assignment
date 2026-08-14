"""
PII Extraction Benchmarking and Accuracy Metrics Calculator.

Authored by Rohit.

Implements bidirectional span overlap scoring against exhaustively annotated ground truth:
- Enforces mutual overlap thresholds (default: >= 50% mutual intersection)
- Computes per-category and micro/macro aggregates for Precision, Recall, F1, and Strict Accuracy
- Generates masked token representations to display error shapes without leaking real secrets
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

__author__ = "Rohit"
__all__ = [
    "GroundTruthAnnotation",
    "PerformanceMetrics",
    "calculate_metrics",
    "mask_sensitive_token",
    "load_ground_truth_file",
    "Annotation",
    "Metrics",
    "score",
    "load_ground_truth",
    "mask",
]

OVERLAP_RATIO_FLOOR: float = 0.5


def mask_sensitive_token(plain_text: str) -> str:
    """
    Produce an abstract shape mask of a sensitive string:
    'Rohit Sharma' -> 'Aaaaa Aaaaaa'
    '9876543210' -> '9999999999'
    """
    masked_chars: List[str] = []
    for char in plain_text.strip()[:48]:
        if char.isupper():
            masked_chars.append("A")
        elif char.islower():
            masked_chars.append("a")
        elif char.isdigit():
            masked_chars.append("9")
        else:
            masked_chars.append(char)
    return "".join(masked_chars)


@dataclass(frozen=True)
class GroundTruthAnnotation:
    """Ground truth span entry."""

    entity_type: str
    start_offset: int
    end_offset: int
    literal_text: str = ""

    # Compatibility properties
    @property
    def start(self) -> int:
        return self.start_offset

    @property
    def end(self) -> int:
        return self.end_offset

    @property
    def text(self) -> str:
        return self.literal_text


@dataclass
class PerformanceMetrics:
    """True Positives, False Positives, False Negatives, and derivative scores."""

    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    # Compatibility properties
    @property
    def tp(self) -> int:
        return self.true_positives

    @property
    def fp(self) -> int:
        return self.false_positives

    @property
    def fn(self) -> int:
        return self.false_negatives

    @property
    def precision(self) -> float:
        denom = self.true_positives + self.false_positives
        return (self.true_positives / denom) if denom > 0 else 0.0

    @property
    def recall(self) -> float:
        denom = self.true_positives + self.false_negatives
        return (self.true_positives / denom) if denom > 0 else 0.0

    @property
    def f1_score(self) -> float:
        p, r = self.precision, self.recall
        return (2 * p * r / (p + r)) if (p + r) > 0 else 0.0

    @property
    def strict_accuracy(self) -> float:
        denom = self.true_positives + self.false_positives + self.false_negatives
        return (self.true_positives / denom) if denom > 0 else 0.0

    # Compatibility alias
    @property
    def accuracy(self) -> float:
        return self.strict_accuracy

    @property
    def f1(self) -> float:
        return self.f1_score


def load_ground_truth_file(filepath: Union[str, Path]) -> Tuple[List[GroundTruthAnnotation], int, int]:
    """Parse ground truth annotations and scored region boundaries from JSON."""
    data = json.loads(Path(filepath).read_text(encoding="utf-8"))
    annotations = [
        GroundTruthAnnotation(
            entity_type=item["type"],
            start_offset=item["start"],
            end_offset=item["end"],
            literal_text=item.get("text", ""),
        )
        for item in data.get("annotations", [])
    ]
    scored_window = data.get("scored_region", [0, 0])
    return annotations, scored_window[0], scored_window[1]


def calculate_metrics(
    extracted_detections: Sequence[object],
    annotated_ground_truth: Sequence[GroundTruthAnnotation],
    window_start: int,
    window_end: int,
    overlap_threshold: float = OVERLAP_RATIO_FLOOR,
) -> Tuple[Dict[str, PerformanceMetrics], PerformanceMetrics, PerformanceMetrics, List[object], List[GroundTruthAnnotation]]:
    """
    Execute mutual overlap evaluation between detections and ground truth inside window_start..window_end.
    """
    # Scope detections strictly to scored window
    scoped_detections = [
        d for d in extracted_detections
        if getattr(d, "start", 0) >= window_start and getattr(d, "end", 0) <= window_end
    ]

    matched_detection_ids: set[int] = set()
    matched_annotation_ids: set[int] = set()
    category_metrics: Dict[str, PerformanceMetrics] = {}

    for d_idx, det in enumerate(scoped_detections):
        d_type = getattr(det, "entity_type", "")
        d_start = getattr(det, "start", 0)
        d_end = getattr(det, "end", 0)
        d_len = d_end - d_start

        category_metrics.setdefault(d_type, PerformanceMetrics())

        for a_idx, ann in enumerate(annotated_ground_truth):
            if a_idx in matched_annotation_ids:
                continue
            if d_type != ann.entity_type:
                continue

            intersection_start = max(d_start, ann.start_offset)
            intersection_end = min(d_end, ann.end_offset)
            overlap_len = max(0, intersection_end - intersection_start)
            ann_len = ann.end_offset - ann.start_offset

            if d_len > 0 and ann_len > 0:
                if (overlap_len / d_len >= overlap_threshold) and (overlap_len / ann_len >= overlap_threshold):
                    matched_detection_ids.add(d_idx)
                    matched_annotation_ids.add(a_idx)
                    category_metrics[d_type].true_positives += 1
                    break

    # Record false positives
    unmatched_detections = []
    for d_idx, det in enumerate(scoped_detections):
        if d_idx not in matched_detection_ids:
            unmatched_detections.append(det)
            d_type = getattr(det, "entity_type", "")
            category_metrics.setdefault(d_type, PerformanceMetrics()).false_positives += 1

    # Record false negatives
    unmatched_annotations = []
    for a_idx, ann in enumerate(annotated_ground_truth):
        if a_idx not in matched_annotation_ids:
            unmatched_annotations.append(ann)
            category_metrics.setdefault(ann.entity_type, PerformanceMetrics()).false_negatives += 1

    # Aggregate Micro metrics
    micro = PerformanceMetrics(
        true_positives=sum(m.true_positives for m in category_metrics.values()),
        false_positives=sum(m.false_positives for m in category_metrics.values()),
        false_negatives=sum(m.false_negatives for m in category_metrics.values()),
    )

    # Aggregate Macro metrics (mean across distinct entity types)
    if category_metrics:
        total_p = sum(m.precision for m in category_metrics.values())
        total_r = sum(m.recall for m in category_metrics.values())
        total_f1 = sum(m.f1_score for m in category_metrics.values())
        total_acc = sum(m.strict_accuracy for m in category_metrics.values())
        n = len(category_metrics)
        macro = PerformanceMetrics()
        # Attach computed averages to macro object attributes
        macro.avg_precision = total_p / n
        macro.avg_recall = total_r / n
        macro.avg_f1 = total_f1 / n
        macro.avg_accuracy = total_acc / n
    else:
        macro = PerformanceMetrics()
        macro.avg_precision = 0.0
        macro.avg_recall = 0.0
        macro.avg_f1 = 0.0
        macro.avg_accuracy = 0.0

    return category_metrics, micro, macro, unmatched_detections, unmatched_annotations


# Backwards compatibility definitions
Annotation = GroundTruthAnnotation
Metrics = PerformanceMetrics
mask = mask_sensitive_token
load_ground_truth = load_ground_truth_file
score = calculate_metrics

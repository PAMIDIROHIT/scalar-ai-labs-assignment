"""
Evaluation Report Builder.

Authored by Rohit.

Generates structured, professional Markdown benchmarking reports detailing:
- Run summary metrics (entities redacted, suppressed spans, replacements)
- Breakdown of replacements by OpenXML document partition
- Entity detection distribution
- Precision / Recall / F1 / Accuracy metrics against ground truth
- Masked false negative and false positive error analyses
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Sequence, Union

from .metrics import (
    GroundTruthAnnotation,
    PerformanceMetrics,
    calculate_metrics,
    load_ground_truth_file,
    mask_sensitive_token,
)

__author__ = "Rohit"
__all__ = ["build_markdown_evaluation_report", "write_report"]


def build_markdown_evaluation_report(
    outcome: object,
    ground_truth_path: Union[str, Path],
    output_report_path: Union[str, Path],
) -> str:
    """Generate a Markdown benchmarking report comparing a run outcome against ground truth."""
    annotations, window_start, window_end = load_ground_truth_file(ground_truth_path)

    detections = getattr(outcome, "detections", [])
    category_metrics, micro, macro, fp_list, fn_list = calculate_metrics(
        detections, annotations, window_start, window_end
    )

    doc_in = getattr(outcome, "input_path", "Document.docx")
    doc_out = getattr(outcome, "output_path", "Document-Redacted.docx")
    runtime_sec = getattr(outcome, "seconds", 0.0)

    lines: List[str] = [
        "# DocShield Sanitization Evaluation Report",
        f"**Author**: Rohit | **Engine Version**: 3.2.0\n",
        f"- **Input Document**: `{Path(doc_in).name}`",
        f"- **Sanitized Artifact**: `{Path(doc_out).name}`",
        f"- **Execution Time**: {runtime_sec:.1f}s",
        "",
        "## Executive Summary",
        "",
        f"- **Total Entities Redacted**: {len(detections)}",
        f"- **Non-PII Spans Suppressed by Policy**: {len(getattr(outcome, 'suppressed', []))}",
        f"- **Distinct Mapped Surrogates**: {len(getattr(outcome, 'mapping', {}))}",
        f"- **Total In-Place XML Replacements**: {getattr(outcome, 'total_replacements', 0)}",
        f"- **Glossary Defined Terms Learned**: {getattr(outcome, 'defined_terms_learned', 0)}",
        "",
        "### Replacements by OpenXML Container",
        "",
        "| Partition | Replacements |",
        "|:---|---:|",
    ]

    rewrite_counts = getattr(outcome, "rewrite_counts", {})
    if rewrite_counts:
        for container, count in sorted(rewrite_counts.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"| `{container}` | {count:,} |")
    else:
        lines.append("| `body` | 0 |")

    lines.extend([
        "",
        "### Detections by Entity Classification",
        "",
        "| Category | Count |",
        "|:---|---:|",
    ])

    entity_counts = getattr(outcome, "entity_counts", {})
    for ent_type, count in sorted(entity_counts.items(), key=lambda x: x[1], reverse=True):
        lines.append(f"| `{ent_type}` | {count:,} |")

    # Image summary
    image_findings = getattr(outcome, "image_findings", {})
    if image_findings:
        lines.extend([
            "",
            "### Embedded Media Findings",
            "",
            "| Media Part | Redacted Features |",
            "|:---|---:|",
        ])
        for media_name, count in image_findings.items():
            lines.append(f"| `{media_name}` | {count} |")

    lines.extend([
        "",
        "## Benchmark Accuracy vs Ground Truth",
        "",
        f"- **Total Annotations in Dataset**: {len(annotations)}",
        f"- **Scored Evaluation Window**: Characters `{window_start}` to `{window_end}`",
        f"- **Mutual Overlap Constraint**: >= 50% intersection required for true positive match",
        "",
        "| Entity Type | TP | FP | FN | Accuracy | Precision | Recall | F1-Score |",
        "|:---|---:|---:|---:|---:|---:|---:|---:|",
    ])

    for ent_type, m in sorted(category_metrics.items()):
        lines.append(
            f"| `{ent_type}` | {m.true_positives} | {m.false_positives} | {m.false_negatives} | "
            f"{m.strict_accuracy:.3f} | {m.precision:.3f} | {m.recall:.3f} | {m.f1_score:.3f} |"
        )

    macro_p = getattr(macro, "avg_precision", macro.precision)
    macro_r = getattr(macro, "avg_recall", macro.recall)
    macro_f1 = getattr(macro, "avg_f1", macro.f1_score)

    lines.extend([
        f"| **Micro (Overall Aggregate)** | **{micro.true_positives}** | **{micro.false_positives}** | **{micro.false_negatives}** | "
        f"**{micro.strict_accuracy:.3f}** | **{micro.precision:.3f}** | **{micro.recall:.3f}** | **{micro.f1_score:.3f}** |",
        f"| **Macro (Class Average)** | — | — | — | — | **{macro_p:.3f}** | **{macro_r:.3f}** | **{macro_f1:.3f}** |",
        "",
        "### Masked Error Analysis (False Negatives)",
        "",
        "Values are represented as abstract character masks (`A` = uppercase, `a` = lowercase, `9` = digit) to prevent PII re-identification in benchmark logs:",
        "",
        "| Type | Span Boundary | Value Mask |",
        "|:---|:---|:---|",
    ])

    if fn_list:
        for fn in fn_list:
            mask_repr = f"`{mask_sensitive_token(fn.literal_text)}`" if fn.literal_text else "*(literal withheld)*"
            lines.append(f"| `{fn.entity_type}` | {fn.start_offset}–{fn.end_offset} | {mask_repr} |")
    else:
        lines.append("| — | — | *None (100% Recall)* |")

    report_content = "\n".join(lines) + "\n"
    Path(output_report_path).write_text(report_content, encoding="utf-8")
    return report_content


# Compatibility alias
write_report = build_markdown_evaluation_report

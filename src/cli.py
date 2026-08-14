"""
Command-Line Interface (CLI) for DocShield.

Authored by Rohit.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .benchmarks.report_generator import build_markdown_evaluation_report
from .engine import SanitizationEngine

__author__ = "Rohit"
__all__ = ["entry_point", "main"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="docshield",
        description="DocShield: Enterprise PII Redaction & Document Sanitization System (by Rohit)",
    )
    parser.add_argument("input", type=Path, help="Path to input .docx document")
    parser.add_argument("output", type=Path, help="Destination path for sanitized .docx")
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Optional markdown path to export evaluation report",
    )
    parser.add_argument(
        "--ground-truth",
        type=Path,
        default=None,
        help="Optional ground truth annotations JSON for accuracy benchmarking",
    )
    parser.add_argument(
        "--no-gliner",
        action="store_true",
        help="Disable GLiNER zero-shot transformer model",
    )
    parser.add_argument(
        "--no-images",
        action="store_true",
        help="Disable embedded image redaction (OCR / QR / Face / Logo)",
    )
    parser.add_argument(
        "--no-logos",
        action="store_true",
        help="Disable blanking of isolated brand mark images",
    )

    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        return 1

    print(f"[*] Initializing DocShield Engine (Authored by Rohit)...")
    engine = SanitizationEngine(
        use_gliner=not args.no_gliner,
        redact_images=not args.no_images,
        redact_logos=not args.no_logos,
    )

    print(f"[*] Sanitizing document: {args.input} -> {args.output}")
    outcome = engine.process(args.input, args.output)

    print("\n" + "=" * 60)
    print("DocShield Sanitization Summary")
    print("=" * 60)
    print(f"  Entities Redacted     : {len(outcome.detections):,}")
    print(f"  Suppressed by Policy  : {len(outcome.suppressed):,}")
    print(f"  Distinct Surrogates   : {len(outcome.mapping):,}")
    print(f"  Total In-Place Rewrites: {outcome.total_replacements:,}")
    print(f"  Execution Time        : {outcome.seconds:.1f}s")
    print("=" * 60)

    if args.report and args.ground_truth:
        if not args.ground_truth.exists():
            print(f"Warning: Ground truth file not found: {args.ground_truth}", file=sys.stderr)
        else:
            print(f"[*] Compiling benchmark report -> {args.report}")
            build_markdown_evaluation_report(outcome, args.ground_truth, args.report)
            print(f"[+] Report generated successfully.")

    return 0


def entry_point():
    sys.exit(main())


if __name__ == "__main__":
    entry_point()

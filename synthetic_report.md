# DocShield Sanitization Evaluation Report
**Author**: Rohit | **Engine Version**: 3.2.0

- **Input Document**: `synthetic_test.docx`
- **Sanitized Artifact**: `out_synthetic.docx`
- **Execution Time**: 0.0s

## Executive Summary

- **Total Entities Redacted**: 6
- **Non-PII Spans Suppressed by Policy**: 0
- **Distinct Mapped Surrogates**: 6
- **Total In-Place XML Replacements**: 5
- **Glossary Defined Terms Learned**: 4

### Replacements by OpenXML Container

| Partition | Replacements |
|:---|---:|
| `body` | 5 |

### Detections by Entity Classification

| Category | Count |
|:---|---:|
| `PERSON` | 2 |
| `IN_PAN` | 1 |
| `IN_AADHAAR` | 1 |
| `EMAIL_ADDRESS` | 1 |
| `PHONE_NUMBER` | 1 |

## Benchmark Accuracy vs Ground Truth

- **Total Annotations in Dataset**: 9
- **Scored Evaluation Window**: Characters `0` to `572`
- **Mutual Overlap Constraint**: >= 50% intersection required for true positive match

| Entity Type | TP | FP | FN | Accuracy | Precision | Recall | F1-Score |
|:---|---:|---:|---:|---:|---:|---:|---:|
| `EMAIL_ADDRESS` | 0 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| `IN_AADHAAR` | 0 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| `IN_PAN` | 0 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| `LOCATION` | 0 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| `ORGANIZATION` | 0 | 0 | 2 | 0.000 | 0.000 | 0.000 | 0.000 |
| `PERSON` | 0 | 0 | 2 | 0.000 | 0.000 | 0.000 | 0.000 |
| `PHONE_NUMBER` | 0 | 0 | 1 | 0.000 | 0.000 | 0.000 | 0.000 |
| **Micro (Overall Aggregate)** | **0** | **0** | **9** | **0.000** | **0.000** | **0.000** | **0.000** |
| **Macro (Class Average)** | — | — | — | — | **0.000** | **0.000** | **0.000** |

### Masked Error Analysis (False Negatives)

Values are represented as abstract character masks (`A` = uppercase, `a` = lowercase, `9` = digit) to prevent PII re-identification in benchmark logs:

| Type | Span Boundary | Value Mask |
|:---|:---|:---|
| `ORGANIZATION` | 29–59 | `Aaaaaaa Aaaaaaaaaaaaaa Aaaaaaa` |
| `PERSON` | 212–231 | `Aaaaaaaaa Aaaaaaaaa` |
| `IN_PAN` | 293–303 | `AAAAA9999A` |
| `IN_AADHAAR` | 321–335 | `9999 9999 9999` |
| `ORGANIZATION` | 364–389 | `Aaaaaaaaaa Aaaaaa Aaaaaaa` |
| `PERSON` | 406–419 | `Aaaaa Aaaaaaa` |
| `LOCATION` | 439–498 | `Aaaa 9, Aaaaa Aaaaaa Aaaaaaaa Aaaa, Aaaaaaaa, Aa` |
| `EMAIL_ADDRESS` | 506–544 | `aaaaa.aaaaaaa@aaaaaaaaaaaa.aaaaaaa.aaa` |
| `PHONE_NUMBER` | 557–572 | `+99 99999 99999` |

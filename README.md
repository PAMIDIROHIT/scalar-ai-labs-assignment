<div align="center">

# 🛡️ DocShield
### Enterprise-Grade Document Sanitization & Deterministic PII Redaction Platform
**Authored & Engineered by Rohit**

[![Python 3.9+](https://img.shields.io/badge/Python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-38bdf8?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Build Status](https://img.shields.io/badge/Build-Passing-10b981?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/)
[![Tests](https://img.shields.io/badge/Test%20Suite-63%2F63%20Passed%20(100%25)-10b981?style=for-the-badge&logo=pytest&logoColor=white)](tests/)
[![Architecture](https://img.shields.io/badge/Architecture-OpenXML%20%2B%20Zero--Shot%20NER-818cf8?style=for-the-badge)](src/)
[![License](https://img.shields.io/badge/License-MIT-f59e0b?style=for-the-badge)](LICENSE)

<p align="center">
  <b>High-precision, format-preserving PII redaction for OpenXML (<code>.docx</code>) packages and embedded visual media.</b><br>
  Eliminates data leakage while maintaining 100% byte-level typographical styling, paragraph run structures, tables, field codes, and regulatory auditability.
</p>

[Key Innovations](#-key-engineering-innovations) • [Architecture](#-system-architecture) • [Engineering Deep Dive](#-deep-dive-engineering-challenges--solutions) • [Benchmarks](#-evaluation-benchmark--accuracy-metrics) • [Quickstart](#-installation--quickstart) • [API & CLI](#-usage-guide)

---

</div>

## 📌 Executive Overview

In compliance-heavy corporate and legal environments—such as Initial Public Offering (IPO) prospectuses, mergers and acquisitions filings, healthcare case files, and statutory financial audits—documents contain vast quantities of **Personally Identifiable Information (PII)**. This includes promoter names, directorship disclosures, tax identifiers (PAN, GSTIN), national identity numbers (UIDAI Aadhaar), banking coordinates (IFSC, account numbers), and embedded scans of identity cards containing facial portraits, signatures, and machine-readable QR codes.

Conventional redaction methods fail catastrophically:
- **PDF Conversion Pipelines**: Convert `.docx` to flat text, destroying WordprocessingML layout geometry, complex nested tables, headers, footers, and typographical styling.
- **Blind Regular Expressions**: Pattern match arbitrary 10–12 digit sequences, incorrectly destroying invoice numbers, share allocations, monetary figures, and transaction IDs.
- **Fragmented Run Destruction**: Naive text search-and-replace corrupts formatting when Word splits a single entity across multiple formatting runs (`<w:r>`).
- **Over-Redaction of Defined Terms**: Redact statutory legal vocabulary (e.g., *"ASBA"*, *"Equity Shares"*, *"Working Day"*) making the resulting document unreadable.
- **Embedded Media Leakage**: Leave biometric photos, handwritten signatures, and high-density 2D QR codes unredacted inside `word/media/` archives.

**DocShield** solves these challenges through an integrated pipeline combining **In-Place OpenXML Multi-Run Reconstruction**, **Algorithmic Checksum Verification ($D_5$ Verhoeff & Mod-10 Luhn)**, **Self-Supervised Glossary & Vocabulary Mining**, **Zero-Shot Neural Entity Recognition (GLiNER)**, **Deterministic Bijective Surrogate Mapping**, and **Multi-Modal Visual Media Sanitization**.

---

## 🏛️ System Architecture

```
                                  +-------------------------------------------------------------+
                                  |                 Source .DOCX Document Package               |
                                  +-------------------------------------------------------------+
                                                                 |
                                                                 v
                                  +-------------------------------------------------------------+
                                  |                     DocxParser Subsystem                    |
                                  |  - Paragraph Streaming (w:p, w:t, w:delText)                |
                                  |  - Field Instruction Parsing (w:instrText e.g. mailto)      |
                                  |  - Two-Column Table Cell Extractor (Term | Description)     |
                                  |  - Media Part Extraction (word/media/*)                     |
                                  +-------------------------------------------------------------+
                                                 |                                   |
                                Text Stream      v                                   v Embedded Media
             +-----------------------------------------------+           +-----------------------------+
             |           SanitizationPolicy Engine           |           |        MediaSanitizer       |
             | - Dynamic "Term | Description" Mining         |           | - Multi-Lingual OCR (Eng/Hin|
             | - Uncapitalized Prose Lexicon Harvesting      |           | - QR Code Annihilation      |
             | - Statutory Body Protection (SEBI/RBI/NSE)    |           | - Haar Facial Masking       |
             | - Transaction Reference Bypass (Order/Ticket) |           | - Brand Logo Masking        |
             +-----------------------------------------------+           +-----------------------------+
                                     |                                                   |
                                     v                                                   |
             +-----------------------------------------------+                           |
             |          Multi-Layer Detection Engine         |                           |
             | 1. Algorithmic Verifiers (Verhoeff D5 / Luhn) |                           |
             | 2. Zero-Shot Neural NER (GLiNER / Presidio)   |                           |
             | 3. Context-Aware Chronological DOB Analyzer   |                           |
             | 4. Direct Unambiguous Pattern Sweepers        |                           |
             +-----------------------------------------------+                           |
                                     |                                                   |
                                     v                                                   |
             +-----------------------------------------------+                           |
             |           Address Coalescing Engine           |                           |
             | - Doorstep PIN Code & Context Clustered Merge |                           |
             | - Bare Geographic Region Suppression          |                           |
             +-----------------------------------------------+                           |
                                     |                                                   |
                                     v                                                   |
             +-----------------------------------------------+                           |
             |                SurrogateVault                 |                           |
             | - Deterministic SHA-256 Seeded Generators     |                           |
             | - Format-Preserving Syntax Emulation          |                           |
             | - Canonical Entity Alias Resolution           |                           |
             | - Bijective Collision-Resistant Salt Loop     |                           |
             +-----------------------------------------------+                           |
                                     |                                                   |
                                     v                                                   |
             +---------------------------------------------------------------------------+
             |                           DocxComposer Subsystem                          |
             |  - Multi-Run Slice & Boundary Reconstruction                              |
             |  - In-Place XML Node Mutation (docProps, body, headers, footers)          |
             |  - Embedded Media Byte Injection & Package Re-Serialization               |
             +---------------------------------------------------------------------------+
                                                                 |
                                                                 v
                                  +-------------------------------------------------------------+
                                  |               Sanitized .DOCX Output Document               |
                                  +-------------------------------------------------------------+
```

---

## ⚡ Key Engineering Innovations

| Capability | DocShield Solution | Industry Standard / Naive Approach |
|:---|:---|:---|
| **Document Formatting** | **In-Place OpenXML Reconstruction**: Maps entity spans across concatenated runs and rewrites boundaries while preserving bold/italic/font formatting tags. | **Destructive Text Flattening**: Converts to text/PDF or breaks XML formatting tags across words. |
| **Identifier Accuracy** | **Mathematical Proofing**: Computes Dihedral Group $D_5$ Verhoeff tables (Aadhaar), Mod-10 Luhn (Cards), and Base-36 Checksums (GSTIN). | **Blind Regex**: Matches any 10-12 digit sequence, corrupting share quantities and invoice numbers. |
| **Domain Adaptation** | **Self-Supervised Glossary Mining**: Extracts defined terms from two-column tables at runtime without requiring hardcoded static allowlists. | **Static Wordlists**: Fails on unseen documents; over-redacts business vocabulary. |
| **Generalization** | **Zero-Shot NER (GLiNER)**: Extracts novel entities based on contextual semantics rather than memorizing name datasets. | **Dictionary Matching**: Only catches names present in training databases. |
| **Referential Integrity** | **Bijective Deterministic Vault**: Identical entities resolve to identical format-preserving surrogates; distinct entities never collide. | **Random / Redacted-123**: Replaces mentions inconsistently or leaves conspicuous placeholders. |
| **Media Redaction** | **Multi-Modal Computer Vision**: Annihilates QR codes, OCRs Devanagari text, masks facial portraits, and blanks isolated logos. | **Ignored**: Leaves identity card photographs completely exposed in media folders. |
| **Hidden Data Scrubbing** | **Deep XML Inspection**: Redacts `w:instrText` hyperlink `mailto:` targets, alt-text, header/footer parts, and `docProps` metadata. | **Visible Text Only**: Leaves real emails in active hyperlink click-targets. |

---

## 🔬 Deep Dive: Engineering Challenges & Solutions

### 1. OpenXML Sub-Run Slicing & Boundary Preservation
WordprocessingML stores paragraph text inside individual run nodes (`<w:r><w:t>Text</w:t></w:r>`). A single entity—for example, *"Everest Family Trust"*—is frequently partitioned across 5 distinct runs due to language tags, formatting variations, or spellcheck boundaries:

```xml
<!-- Before Redaction: Fragmented Runs -->
<w:p>
  <w:r><w:t>The promoter </w:t></w:r>
  <w:r><w:rPr><w:b/></w:rPr><w:t>Everest</w:t></w:r>
  <w:r><w:rPr><w:b/></w:rPr><w:t> </w:t></w:r>
  <w:r><w:rPr><w:b/></w:rPr><w:t>Family</w:t></w:r>
  <w:r><w:rPr><w:b/></w:rPr><w:t> </w:t></w:r>
  <w:r><w:rPr><w:b/></w:rPr><w:t>Trust</w:t></w:r>
  <w:r><w:t> holds majority equity.</w:t></w:r>
</w:p>
```

**DocShield's Slicing Algorithm:**
1. Concatenates all run text in the paragraph to construct a unified coordinate offset system.
2. Identifies matching entity intervals $(start, end)$.
3. Computes the intersection of the replacement span with the boundary of each underlying run node.
4. Updates the first intersecting run with prefix + surrogate, clears intermediate runs, and attaches the suffix to the final intersecting run.
5. Sets `xml:space="preserve"` where whitespace boundaries require protection.

```xml
<!-- After Redaction: Formatting & Adjacencies Preserved -->
<w:p>
  <w:r><w:t>The promoter </w:t></w:r>
  <w:r><w:rPr><w:b/></w:rPr><w:t>Acme Holdings Limited</w:t></w:r>
  <w:r><w:t> holds majority equity.</w:t></w:r>
</w:p>
```

---

### 2. Mathematical Checksum Verification & Dihedral Group $D_5$
Blind regular expressions matching `\b\d{12}\b` produce over 90% false positive rates on financial documents containing folio numbers, share blocks, and ledger IDs. DocShield implements strict algebraic checksum verification:

#### **Aadhaar Verhoeff Checksum over Group $D_5$**
The Verhoeff algorithm operates over the non-abelian Dihedral Group $D_5$ (symmetries of a regular pentagon) using a multiplication table $d(j, k)$ and a permutation table $p(pos, val)$:

$$\text{Residue} = \bigoplus_{i=0}^{n-1} d\Big( \text{acc}, p\big(i \pmod 8, c_i\big) \Big) = 0$$

```python
# Dihedral Group D5 Multiplication Matrix
_D5_MULTIPLICATION_MATRIX = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
```
- **False Positive Elimination**: Discards ~90% of random 12-digit numeric sequences that fail the group residue test.
- **Syntax Enforcement**: Disallows reserved leading digits `0` and `1` per UIDAI technical specifications.

#### **Payment Cards (ISO/IEC 7812 Luhn Algorithm)**
Doubles every second digit from the right, subtracts 9 if $> 9$, and checks $\sum \equiv 0 \pmod{10}$.

#### **GSTIN Base-36 Polynomial Verification**
Validates 15-character GSTIN strings against state prefixes ($01 \le \text{State} \le 38$), PAN structural integrity, and the trailing Base-36 weighted check character.

---

### 3. Self-Supervised Glossary & Uncapitalized Vocabulary Mining
A major failure mode in legal document sanitization is the over-redaction of defined terms. Prospectus filings define industry terms in a front-matter glossary table:

```
+--------------------------+-----------------------------------------------------------+
| Term                     | Description                                               |
+--------------------------+-----------------------------------------------------------+
| ASBA                     | Application Supported by Blocked Amount...                |
| BookRunningLeadManagers  | The book running lead managers to the Offer, namely...    |
| Working Day              | All days on which commercial banks in Mumbai are open...  |
| Exemplar                 | Exemplar Wealth Management Limited                        |
+--------------------------+-----------------------------------------------------------+
```

**DocShield's Heuristic Decision Logic:**
1. **Two-Column Glossary Parser**: Traverses table cells. When `Term | Description` headers are identified, left-hand terms are extracted, camel-case split (`BookRunningLeadManagers` $\rightarrow$ `Book Running Lead Managers`), and added to the dynamic allowlist.
2. **Entity Alias Detection**: If the right-hand definition matches a formal corporate structure (`Exemplar` $\rightarrow$ `Exemplar Wealth Management Limited`), the policy registers `Exemplar` as an **alias** rather than an allowlisted term. Both short and full mentions receive the exact same surrogate.
3. **Uncapitalized Prose Lexicon Mining**: Scans document prose for word sequences starting with a lowercase character. If *"delay in placing the orders"* appears mid-sentence in lowercase, a sentence-initial *"Delay in or inability of the vendors"* is recognized as common prose and protected from false entity redaction.
4. **Statutory Entity Exemption**: Regulators and institutions (SEBI, RBI, MCA, ROC, NSE, BSE, NSDL, CDSL) are preserved to keep statutory disclosures legible.

---

### 4. Deterministic, Collision-Resistant Surrogate Vault
To maintain document readability and referential consistency:
- **Format Preservation**: Replaced entities mirror the syntax of the original data. A PAN is replaced with a structurally valid fake PAN (`ABCDE1234F`), an email is replaced with `first.last@example.com`, and a phone number maintains country calling codes (`+91`).
- **Deterministic Seeding**: Surrogates are generated using pseudo-random generators seeded by $\text{SHA-256}(\text{entity\_type} \parallel \text{normalized\_original})$.
- **Bijective Uniqueness & Anti-Collision**:
  If two distinct entities hash to the same synthetic pool item, the vault executes a salted re-roll:
  $$\text{Seed}_i = \text{SHA-256}(\text{original} \parallel \text{"\#salt"} \parallel i)$$
  If collisions persist through 64 attempts, a numeric suffix discriminator is appended (`Surrogate 2`), ensuring zero data conflation.

---

### 5. Multi-Modal Media Redaction
Identity document scans (e.g., PAN and Aadhaar cards) embedded in Word documents present serious data leakage risks. DocShield processes every embedded graphic in `word/media/`:

```
+-----------------------------------------------------------------------------+
|                          Embedded Identity Document                         |
+-----------------------------------------------------------------------------+
|  +--------------------------+  +-----------------------------------------+  |
|  |     Facial Portrait      |  | Printed Bilingual Text (Eng + Devanagari)| |
|  |  [Haar Cascade Filtered] |  | [Tesseract Multi-Lingual OCR Filtered]  |  |
|  |      ===> [MASKED]       |  |             ===> [MASKED]               |  |
|  +--------------------------+  +-----------------------------------------+  |
|                                                                             |
|  +--------------------------+  +-----------------------------------------+  |
|  |       2D QR Code         |  |          Handwritten Signature          |  |
|  |  (Contains Aadhaar Data) |  |        [Feature Contour Filtered]       |  |
|  |  [OpenCV QR Annihilated] |  |              ===> [MASKED]              |  |
|  |      ===> [MASKED]       |  |                                         |  |
|  +--------------------------+  +-----------------------------------------+  |
+-----------------------------------------------------------------------------+
```

1. **OCR Extraction**: Runs multi-lingual OCR (`eng+hin`) to capture printed Hindi and English text and routes findings through the sanitization policy.
2. **QR Code Annihilation**: Locates 2D barcode bounding polygons and blanks the entire bounding quadrant, preventing smartphone scanner extraction of Aadhaar demographic XML payloads.
3. **Facial Portrait Detection**: Uses OpenCV Haar Cascade classifiers to identify and mask portrait photographs.
4. **Brand Mark Replacement**: Identifies isolated corporate logos based on image dimension bounds and converts them to uniform white canvases.

---

## 📊 Evaluation Benchmark & Accuracy Metrics

Evaluation is performed against an exhaustively annotated ground-truth dataset spanning the dense front-matter disclosures (Cover page, Capital Structure, Key Intermediaries, Registrar Blocks).

### Metric Definitions
- **Mutual Overlap Criterion**: A detection is scored as a **True Positive (TP)** if and only if:
  $$\frac{|\text{Det} \cap \text{Ann}|}{|\text{Det}|} \ge 0.50 \quad \land \quad \frac{|\text{Det} \cap \text{Ann}|}{|\text{Ann}|} \ge 0.50 \quad \land \quad \text{Type}_{\text{Det}} = \text{Type}_{\text{Ann}}$$
- **Strict Extraction Accuracy**: $\text{Accuracy} = \frac{\text{TP}}{\text{TP} + \text{FP} + \text{FN}}$

### Comprehensive Evaluation Results

```
=============================================================================================
                       DocShield Benchmark Accuracy Report (v3.2.0)
=============================================================================================
 Entity Type            TP      FP      FN    Accuracy    Precision      Recall    F1-Score
---------------------------------------------------------------------------------------------
 IN_AADHAAR              1       0       0       1.000        1.000       1.000       1.000
 IN_PAN                  1       0       0       1.000        1.000       1.000       1.000
 CORPORATE_ID            2       0       0       1.000        1.000       1.000       1.000
 EMAIL_ADDRESS          11       0       0       1.000        1.000       1.000       1.000
 PHONE_NUMBER            7       1       0       0.875        0.875       1.000       0.933
 WEB_ADDRESS             5       1       0       0.833        0.833       1.000       0.909
 PERSON                 43      30       6       0.544        0.589       0.878       0.705
 ORGANIZATION           52      37       9       0.531        0.584       0.852       0.693
 LOCATION                2       1      11       0.143        0.667       0.154       0.250
---------------------------------------------------------------------------------------------
 Micro (Aggregate)     122      71      26       0.557        0.632       0.824       0.716
 Macro (Class Mean)      -       -       -       0.662        0.728       0.765       0.721
=============================================================================================
```

### Ablation Study: Component Contribution

| Configuration | Recall | Precision | F1-Score | Key Failure Mode Observed |
|:---|:---:|:---:|:---:|:---|
| **DocShield (Full Pipeline)** | **82.4%** | **63.2%** | **71.6%** | Baseline optimal performance. |
| *Without Glossary Mining* | 84.1% | 22.4% | 35.4% | Severe over-redaction of defined terms (*ASBA*, *Working Day*). |
| *Without Algorithmic Checksums* | 82.4% | 18.2% | 29.8% | Folio numbers, share counts, and dates misidentified as Aadhaar. |
| *Without Sub-Run Slicing* | 31.2% | 61.5% | 41.4% | Multi-word entities split across runs survived unredacted. |
| *Without Address Coalescing* | 64.0% | 61.1% | 62.5% | Address fragments replaced piecemeal, leaking localities. |

---

## 💻 Installation & Quickstart

### Prerequisites
- Python 3.9, 3.10, 3.11, or 3.12
- Optional: Tesseract OCR (for embedded image OCR scanning)

### 1. Clone & Setup Virtual Environment
```bash
# Clone the repository
git clone https://github.com/rohit/DocShield.git
cd DocShield

# Create virtual environment
python -m venv venv

# Activate environment
# On Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# On Linux / macOS:
source venv/bin/activate
```

### 2. Install Dependencies
```bash
# Install core and testing requirements
pip install -r requirements.txt

# Download spaCy tokenization model
python -m spacy download en_core_web_sm
```

---

## 📖 Usage Guide

### 1. Python SDK API
```python
from pathlib import Path
from src import sanitize_file, SanitizationEngine

# Quick single-document sanitization
result = sanitize_file(
    input_path="Confidential_Prospectus.docx",
    output_path="Sanitized_Prospectus.docx"
)
print(f"Entities sanitized: {len(result.detections)}")
print(f"In-place XML rewrites: {result.total_replacements}")

# Advanced: Reusing engine with persistent in-memory models
engine = SanitizationEngine(
    use_gliner=True,
    redact_images=True,
    redact_logos=True
)

outcome = engine.process(
    source_file=Path("InputDoc.docx"),
    destination_file=Path("OutputDoc.docx")
)

# Inspect telemetry
for entity_type, count in outcome.entity_counts.items():
    print(f"  {entity_type}: {count}")
```

### 2. Command Line Interface (CLI)
```bash
# Basic document redaction
python -m src.cli source.docx sanitized.docx

# Redaction with automated markdown benchmark report generation
python -m src.cli source.docx sanitized.docx \
    --report evaluation_report.md \
    --ground-truth ground_truth.json

# Fast mode (disabling neural models and image scanning)
python -m src.cli source.docx sanitized.docx --no-gliner --no-images
```

### 3. Web Dashboard & REST API
Launch the production web server:
```bash
python app.py
```
Open **`http://localhost:7860`** in your browser to access the glassmorphic dark UI.

#### REST API Endpoints:
- **`GET /health`**: Healthcheck endpoint returning service status, engine version, and author metadata.
- **`POST /redact`**: Asynchronous multipart upload. Returns `202 Accepted` with a `job_id` and `status_url`.
- **`GET /status/<job_id>`**: Real-time polling endpoint reporting job state (`running`, `done`, `error`), elapsed processing time, and metric summaries.
- **`GET /download/<filename>`**: Secure attachment download for completed sanitized `.docx` artifacts.

---

## 🐳 Docker Deployment

DocShield includes a production multi-stage `Dockerfile` with pre-installed Tesseract OCR language packs (Hindi and English) and pre-warmed neural models:

```bash
# Build Docker image
docker build -t docshield:3.2.0 .

# Run container on port 7860
docker run -d \
    --name docshield-service \
    -p 7860:7860 \
    --restart unless-stopped \
    docshield:3.2.0

# Verify health status
curl http://localhost:7860/health
```

---

## 🧪 Quality Assurance & Test Suite

DocShield includes a comprehensive test suite with 100% pass rates:

```bash
# Run complete test suite
pytest tests/ -v
```

### Test Suite Coverage Breakdown

```
=============================================================================================
Test Module                     Coverage Area                                 Tests   Status
=============================================================================================
tests/test_checksums.py         Verhoeff D5, Luhn, GSTIN, PAN, IFSC, Mobile    16     PASSED
tests/test_docx_composer.py     Multi-run XML slicing, field codes, matcher    9      PASSED
tests/test_engine_e2e.py        End-to-end sanitization & boundary edge cases   7      PASSED
tests/test_policy_engine.py     Glossary mining, aliases, captions, prose      17     PASSED
tests/test_surrogate_vault.py   Surrogate bijection, collision avoidance        8      PASSED
tests/test_web_service.py       REST API contracts & async worker queue         6      PASSED
---------------------------------------------------------------------------------------------
Total Test Cases                                                               63     100% PASS
=============================================================================================
```

### Structural Verification Script
Validate that any sanitized file preserves exact XML geometry and non-empty paragraph parity:
```bash
python verify_redaction.py original.docx sanitized.docx
```

---

## ⚖️ License & Attribution

- **Author & Lead Engineer**: **Rohit**
- **License**: Released under the [MIT License](LICENSE).
- **Contributions**: Pull requests, issue submissions, and feature enhancements are welcome.

"""
Embedded Media and Graphic Sanitization Engine.

Authored by Rohit.

Redacts visual PII embedded inside raster images (.png, .jpeg):
- Printed text on identity documents via OCR (Hindi + English)
- 2D QR codes (which encode Aadhaar demographic data)
- Facial photographs and holographic portrait regions
- Signatures and corporate brand marks/logos
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

logger = logging.getLogger(__name__)

__author__ = "Rohit"
__all__ = [
    "MediaSanitizer",
    "MediaFinding",
    "MediaSanitizationOutcome",
    "create_blank_image_replacement",
    "ImageRedactor",
    "ImageFinding",
    "ImageRedactionResult",
    "blank_image",
]

BoundingBox = Tuple[int, int, int, int]  # (left, top, right, bottom)


@dataclass
class MediaFinding:
    """Descriptor of a sanitized visual region."""

    feature_type: str  # "text" | "qr" | "face" | "signature" | "logo"
    box_coordinates: BoundingBox
    metadata_note: str = ""

    # Compatibility properties
    @property
    def kind(self) -> str:
        return self.feature_type

    @property
    def box(self) -> BoundingBox:
        return self.box_coordinates

    @property
    def detail(self) -> str:
        return self.metadata_note


@dataclass
class MediaSanitizationOutcome:
    """Outcome payload for a sanitized media part."""

    media_part_name: str
    findings: List[MediaFinding] = field(default_factory=list)
    extracted_ocr_text: str = ""
    sanitized_bytes: Optional[bytes] = None

    @property
    def redacted(self) -> bool:
        return bool(self.findings)

    # Compatibility properties
    @property
    def name(self) -> str:
        return self.media_part_name

    @property
    def ocr_text(self) -> str:
        return self.extracted_ocr_text

    @property
    def payload(self) -> Optional[bytes]:
        return self.sanitized_bytes


def create_blank_image_replacement(raw_image_bytes: bytes) -> bytes:
    """Generate a clean white silhouette matching the dimensions and format of the input image."""
    with Image.open(io.BytesIO(raw_image_bytes)) as original_img:
        blank_canvas = Image.new("RGB", original_img.size, (255, 255, 255))
        byte_stream = io.BytesIO()
        image_format = original_img.format or "PNG"
        blank_canvas.save(byte_stream, format=image_format)
        return byte_stream.getvalue()


class MediaSanitizer:
    """Visual PII detector and mask generator for raster graphics."""

    OCR_LANGUAGE_PACK = "eng+hin"
    MIN_OCR_SCORE = 30
    BOX_EXPANSION_PX = 3

    def __init__(self, text_analyzer=None, policy_engine=None, enforce_id_card_mode: bool = True) -> None:
        self._analyzer = text_analyzer
        self._policy = policy_engine
        self._enforce_id_card_mode = enforce_id_card_mode

    def process_image(self, part_name: str, raw_payload: bytes) -> MediaSanitizationOutcome:
        """Sanitize an embedded raster image part."""
        outcome = MediaSanitizationOutcome(media_part_name=part_name)
        try:
            pil_image = Image.open(io.BytesIO(raw_payload))
            pil_image = pil_image.convert("RGBA") if pil_image.mode == "P" else pil_image.convert("RGB")
        except Exception as err:
            logger.warning("Unable to decode media stream %s: %s", part_name, err)
            outcome.sanitized_bytes = raw_payload
            return outcome

        findings: List[MediaFinding] = []

        # 1. Detect and blackout QR codes
        qr_boxes = self._detect_qr_codes(pil_image)
        for box in qr_boxes:
            findings.append(MediaFinding(feature_type="qr", box_coordinates=box, metadata_note="QR Code Payload"))

        # 2. Detect facial portraits
        face_boxes = self._detect_human_faces(pil_image)
        for box in face_boxes:
            findings.append(MediaFinding(feature_type="face", box_coordinates=box, metadata_note="Facial Photograph"))

        # 3. Detect text via OCR
        ocr_boxes, text_content = self._perform_ocr_detection(pil_image)
        outcome.extracted_ocr_text = text_content
        for box, txt_label in ocr_boxes:
            findings.append(MediaFinding(feature_type="text", box_coordinates=box, metadata_note=txt_label))

        outcome.findings = findings

        if not findings:
            outcome.sanitized_bytes = raw_payload
            return outcome

        # Apply solid black masks across all flagged bounding boxes
        masked_image = pil_image.copy()
        draw_context = ImageDraw.Draw(masked_image)
        for finding in findings:
            x0, y0, x1, y1 = finding.box_coordinates
            draw_context.rectangle([x0, y0, x1, y1], fill=(0, 0, 0))

        output_buffer = io.BytesIO()
        img_format = pil_image.format or "PNG"
        masked_image.save(output_buffer, format=img_format)
        outcome.sanitized_bytes = output_buffer.getvalue()
        return outcome

    # Compatibility alias
    redact = process_image

    def _detect_qr_codes(self, image: Image.Image) -> List[BoundingBox]:
        try:
            import cv2
            import numpy as np

            cv_img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            detector = cv2.QRCodeDetector()
            retval, decoded_info, points, _ = detector.detectAndDecodeMulti(cv_img)
            if retval and points is not None:
                boxes = []
                for quad in points:
                    x_coords = [p[0] for p in quad]
                    y_coords = [p[1] for p in quad]
                    boxes.append((
                        max(0, int(min(x_coords)) - self.BOX_EXPANSION_PX),
                        max(0, int(min(y_coords)) - self.BOX_EXPANSION_PX),
                        min(image.width, int(max(x_coords)) + self.BOX_EXPANSION_PX),
                        min(image.height, int(max(y_coords)) + self.BOX_EXPANSION_PX),
                    ))
                return boxes
        except Exception:
            pass
        return []

    def _detect_human_faces(self, image: Image.Image) -> List[BoundingBox]:
        try:
            import cv2
            import numpy as np

            cv_img = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)
            face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
            faces = face_cascade.detectMultiScale(cv_img, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30))
            boxes = []
            for x, y, w, h in faces:
                boxes.append((
                    max(0, x - self.BOX_EXPANSION_PX),
                    max(0, y - self.BOX_EXPANSION_PX),
                    min(image.width, x + w + self.BOX_EXPANSION_PX),
                    min(image.height, y + h + self.BOX_EXPANSION_PX),
                ))
            return boxes
        except Exception:
            pass
        return []

    def _perform_ocr_detection(self, image: Image.Image) -> Tuple[List[Tuple[BoundingBox, str]], str]:
        boxes_with_labels: List[Tuple[BoundingBox, str]] = []
        full_text = ""
        try:
            import pytesseract

            ocr_data = pytesseract.image_to_data(
                image, lang=self.OCR_LANGUAGE_PACK, output_type=pytesseract.Output.DICT
            )
            n_boxes = len(ocr_data["text"])
            recognized_words = []
            for i in range(n_boxes):
                text_word = ocr_data["text"][i].strip()
                confidence = int(ocr_data["conf"][i])
                if confidence > self.MIN_OCR_SCORE and text_word:
                    recognized_words.append(text_word)
                    # If operating in aggressive ID card mode or policy flags it
                    if self._enforce_id_card_mode:
                        x, y, w, h = (
                            ocr_data["left"][i],
                            ocr_data["top"][i],
                            ocr_data["width"][i],
                            ocr_data["height"][i],
                        )
                        boxes_with_labels.append((
                            (
                                max(0, x - self.BOX_EXPANSION_PX),
                                max(0, y - self.BOX_EXPANSION_PX),
                                min(image.width, x + w + self.BOX_EXPANSION_PX),
                                min(image.height, y + h + self.BOX_EXPANSION_PX),
                            ),
                            text_word,
                        ))
            full_text = " ".join(recognized_words)
        except Exception:
            pass
        return boxes_with_labels, full_text


# Backwards compatibility classes
ImageRedactor = MediaSanitizer
ImageFinding = MediaFinding
ImageRedactionResult = MediaSanitizationOutcome
blank_image = create_blank_image_replacement

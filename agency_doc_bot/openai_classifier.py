from __future__ import annotations

import base64
from io import BytesIO
import json
from typing import Any

from .core import Classification


CLASSIFICATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "agent_name": {"type": "string"},
        "document_type": {"type": "string"},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": [
        "agent_name",
        "document_type",
        "confidence",
    ],
}


SYSTEM_PROMPT = """You organize insurance agency documents for an authorized private document-organizing workflow.
Identify only:
1. agent_name: the visible person or agent the document belongs to.
2. document_type: the visible document type.
3. confidence: how reliable those two fields are, from 0 to 1.

When a full legal name is clearly visible, transcribe the visible full legal name into agent_name. If the document has labeled surname/given-name fields, use the labels to output the natural full name in given-name then surname order. Do not redact, withhold, mask, or replace the visible owner name; the name is required to file the document correctly.

Use concise document types such as Driver license, Driver license back side, State ID, Government ID back side, Social Security card, Work authorization legal status proof, Work authorization legal status proof back side, Resident health license, Credentials CMS NPN and contact information, Contract, Bank information, Remote access ID screenshot, Birth certificate, Credit report FICO verification, or Other agency document.

Do not label Social Security cards as Work authorization. Do not label Social Security cards as Government ID. Work authorization legal status proof only means an employment authorization card, legal status document, or similar immigration/work-eligibility proof.

If multiple distinct document types are visible in one image, or if either the owner name or document type is unclear, lower confidence below 0.75 so the file goes to AI Bot Review.

Return only JSON matching the schema. Do not include notes, identifiers, side, explanations, or suggested filenames.
"""


def parse_classification_json(raw_text: str) -> Classification:
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as error:
        raise ValueError(f"Model returned invalid JSON: {error}") from error

    confidence = float(payload.get("confidence", -1))
    if confidence < 0 or confidence > 1:
        raise ValueError("Classification confidence must be between 0 and 1.")

    return Classification(
        agent_name=str(payload.get("agent_name", "")).strip(),
        document_type=str(payload.get("document_type", "")).strip(),
        confidence=confidence,
    )


class OpenAIClassifier:
    def __init__(self, *, model: str, timeout_seconds: float = 60.0) -> None:
        self.model = model
        self.timeout_seconds = timeout_seconds

    def classify(self, payload: dict[str, object]) -> Classification:
        from openai import OpenAI

        client = OpenAI(timeout=self.timeout_seconds, max_retries=1)
        response = client.responses.create(
            model=self.model,
            input=[
                {
                    "role": "user",
                    "content": _content_parts(payload),
                }
            ],
            instructions=SYSTEM_PROMPT,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "agency_document_classification",
                    "schema": CLASSIFICATION_SCHEMA,
                    "strict": True,
                }
            },
        )
        return parse_classification_json(response.output_text)


def _content_parts(payload: dict[str, object]) -> list[dict[str, str]]:
    name = str(payload.get("name", "document"))
    mime_type = str(payload.get("mime_type", "application/octet-stream"))
    prompt = (
        f"Classify this agency document. File name: {name}. "
        "Use the visible document content, not just the file name."
    )
    content: list[dict[str, str]] = [{"type": "input_text", "text": prompt}]

    text = str(payload.get("text", "")).strip()
    if text:
        content.append({"type": "input_text", "text": text})

    raw_bytes = payload.get("bytes")
    if isinstance(raw_bytes, bytes):
        if mime_type.startswith("image/"):
            content.extend(_image_content_parts(mime_type, raw_bytes))
        else:
            data_url = _data_url(mime_type, raw_bytes)
            content.append({"type": "input_file", "filename": name, "file_data": data_url})

    return content


def _image_content_parts(mime_type: str, raw_bytes: bytes) -> list[dict[str, str]]:
    parts: list[dict[str, str]] = [
        {"type": "input_image", "image_url": _data_url(mime_type, raw_bytes)}
    ]
    for angle, rotated_bytes in _rotated_jpeg_variants(raw_bytes):
        parts.append({"type": "input_text", "text": f"Same image rotated {angle} degrees for OCR."})
        parts.append({"type": "input_image", "image_url": _data_url("image/jpeg", rotated_bytes)})
    return parts


def _rotated_jpeg_variants(raw_bytes: bytes) -> list[tuple[int, bytes]]:
    try:
        from PIL import Image

        image = Image.open(BytesIO(raw_bytes)).convert("RGB")
    except Exception:
        return []

    variants: list[tuple[int, bytes]] = []
    for angle in (90, 180, 270):
        output = BytesIO()
        image.rotate(angle, expand=True).save(output, format="JPEG", quality=90)
        variants.append((angle, output.getvalue()))
    return variants


def _data_url(mime_type: str, raw_bytes: bytes) -> str:
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"

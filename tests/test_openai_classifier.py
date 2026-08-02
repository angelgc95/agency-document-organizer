from __future__ import annotations

from io import BytesIO
import unittest

from PIL import Image

from agency_doc_bot.openai_classifier import SYSTEM_PROMPT, _content_parts, parse_classification_json


class OpenAIClassifierTests(unittest.TestCase):
    def test_parses_classification_json(self) -> None:
        parsed = parse_classification_json(
            """
            {
              "agent_name": "Alex Example",
              "document_type": "Government ID",
              "confidence": 0.91
            }
            """
        )

        self.assertEqual(parsed.agent_name, "Alex Example")
        self.assertEqual(parsed.document_type, "Government ID")
        self.assertEqual(parsed.confidence, 0.91)

    def test_rejects_out_of_range_confidence(self) -> None:
        with self.assertRaises(ValueError):
            parse_classification_json(
                """
                {
                  "agent_name": "Alex Example",
                  "document_type": "Government ID",
                  "confidence": 2
                }
                """
            )

    def test_schema_only_requires_name_type_and_confidence(self) -> None:
        from agency_doc_bot.openai_classifier import CLASSIFICATION_SCHEMA

        self.assertEqual(
            CLASSIFICATION_SCHEMA["required"],
            ["agent_name", "document_type", "confidence"],
        )

    def test_system_prompt_allows_visible_name_transcription_for_authorized_workflow(self) -> None:
        prompt = SYSTEM_PROMPT.casefold()

        self.assertIn("authorized private document-organizing workflow", prompt)
        self.assertIn("transcribe the visible full legal name", prompt)
        self.assertIn("do not redact", prompt)

    def test_system_prompt_separates_social_security_from_work_authorization(self) -> None:
        prompt = SYSTEM_PROMPT.casefold()

        self.assertIn("do not label social security cards as work authorization", prompt)
        self.assertIn("work authorization legal status proof only", prompt)

    def test_system_prompt_sends_mixed_document_images_to_review(self) -> None:
        prompt = SYSTEM_PROMPT.casefold()

        self.assertIn("multiple distinct document types", prompt)
        self.assertIn("lower confidence below 0.75", prompt)

    def test_content_parts_include_rotated_image_variants(self) -> None:
        buffer = BytesIO()
        Image.new("RGB", (20, 10), color="white").save(buffer, format="JPEG")

        parts = _content_parts(
            {
                "name": "sideways-license.jpeg",
                "mime_type": "image/jpeg",
                "bytes": buffer.getvalue(),
            }
        )

        image_parts = [part for part in parts if part["type"] == "input_image"]
        self.assertEqual(len(image_parts), 4)


if __name__ == "__main__":
    unittest.main()

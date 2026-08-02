from __future__ import annotations

import tempfile
import textwrap
import unittest
from pathlib import Path

from agency_doc_bot.config import load_config


class ConfigTests(unittest.TestCase):
    def test_loads_folder_ids_and_defaults_from_toml(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.toml"
            config_path.write_text(
                textwrap.dedent(
                    """
                    [drive]
                    incoming_folder_id = "incoming"
                    agent_root_folder_id = "agents"
                    review_folder_id = "review"

                    [openai]
                    model = "gpt-5-mini"

                    [classification]
                    confidence_threshold = 0.8

                    [tracker]
                    spreadsheet_id = "sheet-123"
                    sheet_name = "Processed Documents"

                    [notification]
                    recipient_email = "ops@example.com"
                    """
                ),
                encoding="utf-8",
            )

            config = load_config(config_path)

        self.assertEqual(config.drive.incoming_folder_id, "incoming")
        self.assertEqual(config.drive.agent_root_folder_id, "agents")
        self.assertEqual(config.drive.review_folder_id, "review")
        self.assertEqual(config.openai.model, "gpt-5-mini")
        self.assertEqual(config.classification.confidence_threshold, 0.8)
        self.assertEqual(config.tracker.spreadsheet_id, "sheet-123")
        self.assertEqual(config.tracker.sheet_name, "Processed Documents")
        self.assertEqual(config.notification.recipient_email, "ops@example.com")


if __name__ == "__main__":
    unittest.main()

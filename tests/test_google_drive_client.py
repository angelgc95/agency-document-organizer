from __future__ import annotations

import unittest
from pathlib import Path
import tempfile

from agency_doc_bot.google_drive_client import _token_file_has_scopes, incoming_file_from_metadata


class GoogleDriveClientTests(unittest.TestCase):
    def test_builds_incoming_file_from_drive_metadata(self) -> None:
        file = incoming_file_from_metadata(
            {
                "id": "file-1",
                "name": "doc1.jpeg",
                "mimeType": "image/jpeg",
            }
        )

        self.assertEqual(file.file_id, "file-1")
        self.assertEqual(file.name, "doc1.jpeg")
        self.assertEqual(file.mime_type, "image/jpeg")
        self.assertEqual(file.extension, ".jpeg")

    def test_defaults_extension_when_name_has_none(self) -> None:
        file = incoming_file_from_metadata(
            {
                "id": "file-2",
                "name": "scan",
                "mimeType": "application/pdf",
            }
        )

        self.assertEqual(file.extension, ".pdf")

    def test_token_file_scope_check_uses_saved_granted_scopes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            token_path = Path(tmpdir) / "token.json"
            token_path.write_text(
                '{"scopes": ["https://www.googleapis.com/auth/drive"]}',
                encoding="utf-8",
            )

            self.assertTrue(
                _token_file_has_scopes(token_path, ["https://www.googleapis.com/auth/drive"])
            )
            self.assertFalse(
                _token_file_has_scopes(
                    token_path,
                    [
                        "https://www.googleapis.com/auth/drive",
                        "https://www.googleapis.com/auth/spreadsheets",
                    ],
                )
            )


if __name__ == "__main__":
    unittest.main()

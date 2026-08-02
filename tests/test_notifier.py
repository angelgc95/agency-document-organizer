from __future__ import annotations

import unittest

from agency_doc_bot.core import Classification, IncomingFile, OrganizationPlan
from agency_doc_bot.notifier import build_bulk_email
from agency_doc_bot.runner import RunResult


class NotifierTests(unittest.TestCase):
    def test_build_bulk_email_summarizes_all_processed_documents(self) -> None:
        results = [
            RunResult(
                file=IncomingFile(file_id="file-1", name="doc.jpeg", mime_type="image/jpeg", extension=".jpeg"),
                classification=Classification(
                    agent_name="Alex Example",
                    document_type="Government ID",
                    confidence=0.91,
                ),
                plan=OrganizationPlan(
                    file_id="file-1",
                    action="move_to_agent",
                    destination_folder_id="folder-alex",
                    new_name="Alex Example - Government ID - 2026-07-05.jpeg",
                    create_folder_name=None,
                    reason="Matched an existing agent folder.",
                ),
                applied=True,
            )
        ]

        email = build_bulk_email(results, recipient="ops@example.com")

        self.assertEqual(email["to"], "ops@example.com")
        self.assertEqual(email["subject"], "Agency document bot processed 1 document")
        self.assertIn("Organized 1 document.", email["body"])
        self.assertIn("Alex Example - Government ID - 2026-07-05.jpeg", email["body"])
        self.assertIn("Alex Example | Alex Example - Government ID - 2026-07-05.jpeg", email["body"])
        self.assertIn("Incoming Documents is now empty.", email["body"])


if __name__ == "__main__":
    unittest.main()

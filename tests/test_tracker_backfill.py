from __future__ import annotations

import unittest

from agency_doc_bot.core import AgentFolder, IncomingFile
from agency_doc_bot.tracker_backfill import TrackerBackfillRunner, infer_stock_document_type


class FakeDrive:
    def __init__(self) -> None:
        self.agent_folders = [
            AgentFolder(id="folder-alex", name="Alex Example"),
            AgentFolder(id="folder-morgan", name="Morgan Sample"),
        ]
        self.files_by_folder = {
            "folder-alex": [
                IncomingFile(
                    file_id="file-1",
                    name="Alex Example - Government ID - 2026-07-05.jpeg",
                    mime_type="image/jpeg",
                    extension=".jpeg",
                ),
            ],
            "folder-morgan": [
                IncomingFile(
                    file_id="file-2",
                    name="contract.pdf",
                    mime_type="application/pdf",
                    extension=".pdf",
                ),
            ],
        }

    def list_agent_folders(self) -> list[AgentFolder]:
        return self.agent_folders

    def list_files_in_folder(self, folder_id: str) -> list[IncomingFile]:
        return self.files_by_folder.get(folder_id, [])


class TrackerStockTests(unittest.TestCase):
    def test_infers_document_type_from_bot_filename(self) -> None:
        self.assertEqual(
            infer_stock_document_type(
                "Alex Example - Social Security card - 2026-07-05.jpeg",
                "Alex Example",
            ),
            "Social Security card",
        )

    def test_infers_document_type_from_suffixed_bot_filename(self) -> None:
        self.assertEqual(
            infer_stock_document_type(
                "Alex Example - Social Security card - 2026-07-05 (2).jpeg",
                "Alex Example",
            ),
            "Social Security card",
        )

    def test_falls_back_to_document_when_filename_has_no_bot_pattern(self) -> None:
        self.assertEqual(infer_stock_document_type("contract.pdf", "Morgan Sample"), "Document")

    def test_builds_applied_results_for_current_agent_folder_stock(self) -> None:
        runner = TrackerBackfillRunner(drive=FakeDrive())

        results = list(runner.iter_results())

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].classification.agent_name, "Alex Example")
        self.assertEqual(results[0].classification.document_type, "Government ID")
        self.assertEqual(results[0].plan.action, "track_existing_agent_folder")
        self.assertEqual(results[0].plan.destination_folder_id, "folder-alex")
        self.assertTrue(results[0].applied)
        self.assertEqual(results[1].classification.agent_name, "Morgan Sample")
        self.assertEqual(results[1].classification.document_type, "Document")

    def test_max_files_limits_stock_results(self) -> None:
        runner = TrackerBackfillRunner(drive=FakeDrive())

        results = list(runner.iter_results(max_files=1))

        self.assertEqual(len(results), 1)


if __name__ == "__main__":
    unittest.main()

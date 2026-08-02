from __future__ import annotations

import unittest

from agency_doc_bot.bulk import BulkSummary
from agency_doc_bot.cli import format_bulk_summary, format_result
from agency_doc_bot.cli import format_tracker_stock_result
from agency_doc_bot.core import Classification, IncomingFile, OrganizationPlan
from agency_doc_bot.runner import RunResult


class CliTests(unittest.TestCase):
    def test_format_bulk_summary_reports_tracker_and_notification_status(self) -> None:
        summary = BulkSummary(
            processed_count=3,
            tracked_count=3,
            notified=True,
            notification_status="sent",
            incoming_remaining=0,
        )

        self.assertEqual(
            format_bulk_summary(summary),
            "[BULK] processed=3 tracked=3 notification=sent incoming_remaining=0",
        )

    def test_format_result_marks_dry_run_and_destination(self) -> None:
        result = RunResult(
            file=IncomingFile(
                file_id="file-1",
                name="doc1.jpeg",
                mime_type="image/jpeg",
                extension=".jpeg",
            ),
            classification=Classification(
                agent_name="Alex Example",
                document_type="Government ID",
                confidence=0.91,
            ),
            plan=OrganizationPlan(
                file_id="file-1",
                action="move_to_agent",
                destination_folder_id="folder-alex",
                new_name="Alex Example - Government ID - 2026-06-28.jpeg",
                create_folder_name=None,
                reason="Matched an existing agent folder.",
            ),
            applied=False,
        )

        self.assertEqual(
            format_result(result),
            "[DRY RUN] doc1.jpeg -> move_to_agent -> Alex Example - Government ID - 2026-06-28.jpeg",
        )

    def test_verbose_format_result_includes_classification_diagnostics(self) -> None:
        result = RunResult(
            file=IncomingFile(
                file_id="file-2",
                name="doc2.jpeg",
                mime_type="image/jpeg",
                extension=".jpeg",
            ),
            classification=Classification(
                agent_name="Alex",
                document_type="Government ID",
                confidence=0.54,
            ),
            plan=OrganizationPlan(
                file_id="file-2",
                action="move_to_review",
                destination_folder_id="review",
                new_name="Unknown owner - Government ID - 2026-06-28.jpeg",
                create_folder_name=None,
                reason="Classification confidence is below the configured threshold.",
            ),
            applied=False,
        )

        self.assertEqual(
            format_result(result, verbose=True),
            "\n".join(
                [
                    "[DRY RUN] doc2.jpeg -> move_to_review -> Unknown owner - Government ID - 2026-06-28.jpeg",
                    "  detected_owner: Alex",
                    "  document_type: Government ID",
                    "  confidence: 0.54",
                    "  reason: Classification confidence is below the configured threshold.",
                ]
            ),
        )

    def test_format_tracker_stock_result_marks_tracked_stock(self) -> None:
        result = RunResult(
            file=IncomingFile(
                file_id="file-1",
                name="Alex Example - Government ID - 2026-07-05.jpeg",
                mime_type="image/jpeg",
                extension=".jpeg",
            ),
            classification=Classification(
                agent_name="Alex Example",
                document_type="Government ID",
                confidence=1.0,
            ),
            plan=OrganizationPlan(
                file_id="file-1",
                action="track_existing_agent_folder",
                destination_folder_id="folder-alex",
                new_name="Alex Example - Government ID - 2026-07-05.jpeg",
                create_folder_name=None,
                reason="Tracked from current Agent Folders stock.",
            ),
            applied=True,
        )

        self.assertEqual(
            format_tracker_stock_result(result),
            "[TRACKED] Alex Example / Alex Example - Government ID - 2026-07-05.jpeg -> Government ID",
        )


if __name__ == "__main__":
    unittest.main()

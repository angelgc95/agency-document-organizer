from __future__ import annotations

import unittest

from agency_doc_bot.bulk import BulkPostProcessor
from agency_doc_bot.core import Classification, IncomingFile, OrganizationPlan
from agency_doc_bot.runner import RunResult


class FakeTracker:
    def __init__(self) -> None:
        self.calls: list[list[RunResult]] = []

    def append_results(self, results: list[RunResult]) -> None:
        self.calls.append(results)


class FakeNotifier:
    def __init__(self) -> None:
        self.calls: list[list[RunResult]] = []

    def send_bulk_summary(self, results: list[RunResult]) -> None:
        self.calls.append(results)


class FailingNotifier:
    def send_bulk_summary(self, results: list[RunResult]) -> None:
        raise RuntimeError("gmail disabled")


def applied_result(name: str = "doc.jpeg") -> RunResult:
    return RunResult(
        file=IncomingFile(file_id="file-1", name=name, mime_type="image/jpeg", extension=".jpeg"),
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


class BulkPostProcessorTests(unittest.TestCase):
    def test_apply_appends_tracker_and_sends_when_incoming_empty(self) -> None:
        tracker = FakeTracker()
        notifier = FakeNotifier()
        processor = BulkPostProcessor(tracker=tracker, notifier=notifier)
        results = [applied_result()]

        summary = processor.finalize(results, dry_run=False, incoming_remaining=0)

        self.assertEqual(summary.tracked_count, 1)
        self.assertTrue(summary.notified)
        self.assertEqual(summary.notification_status, "sent")
        self.assertEqual(tracker.calls, [results])
        self.assertEqual(notifier.calls, [results])

    def test_apply_tracks_but_does_not_notify_when_incoming_still_has_files(self) -> None:
        tracker = FakeTracker()
        notifier = FakeNotifier()
        processor = BulkPostProcessor(tracker=tracker, notifier=notifier)
        results = [applied_result()]

        summary = processor.finalize(results, dry_run=False, incoming_remaining=2)

        self.assertEqual(summary.tracked_count, 1)
        self.assertFalse(summary.notified)
        self.assertEqual(summary.notification_status, "waiting_for_empty_incoming")
        self.assertEqual(tracker.calls, [results])
        self.assertEqual(notifier.calls, [])

    def test_apply_reports_notification_disabled_when_no_notifier_configured(self) -> None:
        tracker = FakeTracker()
        processor = BulkPostProcessor(tracker=tracker, notifier=None)
        results = [applied_result()]

        summary = processor.finalize(results, dry_run=False, incoming_remaining=0)

        self.assertEqual(summary.tracked_count, 1)
        self.assertFalse(summary.notified)
        self.assertEqual(summary.notification_status, "disabled")

    def test_apply_reports_notification_failed_without_raising(self) -> None:
        processor = BulkPostProcessor(tracker=None, notifier=FailingNotifier())

        summary = processor.finalize([applied_result()], dry_run=False, incoming_remaining=0)

        self.assertFalse(summary.notified)
        self.assertEqual(summary.notification_status, "failed")

    def test_dry_run_never_tracks_or_notifies(self) -> None:
        tracker = FakeTracker()
        notifier = FakeNotifier()
        processor = BulkPostProcessor(tracker=tracker, notifier=notifier)

        summary = processor.finalize([applied_result()], dry_run=True, incoming_remaining=0)

        self.assertEqual(summary.tracked_count, 0)
        self.assertFalse(summary.notified)
        self.assertEqual(summary.notification_status, "skipped")
        self.assertEqual(tracker.calls, [])
        self.assertEqual(notifier.calls, [])


if __name__ == "__main__":
    unittest.main()

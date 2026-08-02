from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .runner import RunResult


class Tracker(Protocol):
    def append_results(self, results: list[RunResult]) -> None: ...


class Notifier(Protocol):
    def send_bulk_summary(self, results: list[RunResult]) -> None: ...


@dataclass(frozen=True)
class BulkSummary:
    processed_count: int
    tracked_count: int
    notified: bool
    notification_status: str
    incoming_remaining: int


class BulkPostProcessor:
    def __init__(
        self,
        *,
        tracker: Tracker | None = None,
        notifier: Notifier | None = None,
    ) -> None:
        self.tracker = tracker
        self.notifier = notifier

    def finalize(
        self,
        results: list[RunResult],
        *,
        dry_run: bool,
        incoming_remaining: int,
    ) -> BulkSummary:
        applied_results = [result for result in results if result.applied]
        if dry_run or not applied_results:
            return BulkSummary(
                processed_count=0,
                tracked_count=0,
                notified=False,
                notification_status="skipped",
                incoming_remaining=incoming_remaining,
            )

        tracked_count = 0
        if self.tracker is not None:
            self.tracker.append_results(applied_results)
            tracked_count = len(applied_results)

        notified = False
        notification_status = "disabled"
        if self.notifier is not None and incoming_remaining == 0:
            try:
                self.notifier.send_bulk_summary(applied_results)
            except Exception:
                notification_status = "failed"
            else:
                notified = True
                notification_status = "sent"
        elif self.notifier is not None:
            notification_status = "waiting_for_empty_incoming"

        return BulkSummary(
            processed_count=len(applied_results),
            tracked_count=tracked_count,
            notified=notified,
            notification_status=notification_status,
            incoming_remaining=incoming_remaining,
        )

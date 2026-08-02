from __future__ import annotations

import unittest

from agency_doc_bot.core import Classification, IncomingFile, OrganizationPlan
from agency_doc_bot.runner import RunResult
from agency_doc_bot.tracker import (
    TRACKER_HEADERS,
    DriveCsvTracker,
    GoogleSheetsTracker,
    _csv_bytes_for_rows,
    rows_for_results,
)


class FakeExecute:
    def __init__(self, response: dict | None = None) -> None:
        self.response = response or {}

    def execute(self) -> dict:
        return self.response


class FakeValues:
    def __init__(self, first_row: list[list[str]] | None) -> None:
        self.first_row = first_row
        self.get_calls: list[dict] = []
        self.update_calls: list[dict] = []
        self.append_calls: list[dict] = []

    def get(self, **kwargs):
        self.get_calls.append(kwargs)
        return FakeExecute({"values": self.first_row or []})

    def update(self, **kwargs):
        self.update_calls.append(kwargs)
        return FakeExecute()

    def append(self, **kwargs):
        self.append_calls.append(kwargs)
        return FakeExecute()


class FakeSpreadsheets:
    def __init__(self, values: FakeValues) -> None:
        self._values = values

    def values(self) -> FakeValues:
        return self._values


class FakeSheetsService:
    def __init__(self, first_row: list[list[str]] | None = None) -> None:
        self.values = FakeValues(first_row)

    def spreadsheets(self) -> FakeSpreadsheets:
        return FakeSpreadsheets(self.values)


class FakeDriveFiles:
    def __init__(self, exported_csv: str) -> None:
        self.exported_csv = exported_csv
        self.update_calls: list[dict] = []

    def export(self, **kwargs):
        return FakeExecute(self.exported_csv.encode("utf-8"))

    def update(self, **kwargs):
        self.update_calls.append(kwargs)
        return FakeExecute({"id": kwargs["fileId"]})


class FakeDriveService:
    def __init__(self, exported_csv: str) -> None:
        self._files = FakeDriveFiles(exported_csv)

    def files(self) -> FakeDriveFiles:
        return self._files


class TrackerTests(unittest.TestCase):
    def test_csv_bytes_for_rows_writes_parseable_csv(self) -> None:
        raw = _csv_bytes_for_rows([TRACKER_HEADERS, ["Alex", "file.jpeg"]])

        self.assertIn(b"Agent / Folder,File", raw)
        self.assertIn(b"Alex,file.jpeg", raw)

    def test_drive_csv_tracker_appends_rows_by_reuploading_csv(self) -> None:
        service = FakeDriveService(
            "Agent / Folder,File\n"
        )
        tracker = DriveCsvTracker(
            service=service,
            spreadsheet_id="sheet-123",
            sheet_name="Processed Documents",
        )

        tracker.append_results([_processed_result()])

        self.assertEqual(service.files().update_calls[0]["fileId"], "sheet-123")
        uploaded = service.files().update_calls[0]["media_body"]._fd.getvalue().decode("utf-8")
        self.assertIn("Alex Example", uploaded)
        self.assertIn("Alex Example - Government ID - 2026-07-05.jpeg", uploaded)

    def test_drive_csv_tracker_does_not_append_duplicate_existing_row(self) -> None:
        existing_rows = [TRACKER_HEADERS] + rows_for_results(
            [_processed_result()],
            processed_at="2026-07-05T10:30:00",
        )
        service = FakeDriveService(_csv_bytes_for_rows(existing_rows).decode("utf-8"))
        tracker = DriveCsvTracker(
            service=service,
            spreadsheet_id="sheet-123",
            sheet_name="Processed Documents",
        )

        tracker.append_results([_processed_result()])

        self.assertEqual(service.files().update_calls, [])

    def test_drive_csv_tracker_replace_results_rebuilds_sheet_rows(self) -> None:
        service = FakeDriveService(
            "Agent / Folder,File\n"
            "Old Agent,old.jpeg\n"
        )
        tracker = DriveCsvTracker(
            service=service,
            spreadsheet_id="sheet-123",
            sheet_name="Processed Documents",
        )

        tracker.replace_results([_processed_result()], processed_at="2026-07-05T10:30:00")

        uploaded = service.files().update_calls[0]["media_body"]._fd.getvalue().decode("utf-8")
        self.assertIn("Agent / Folder,File", uploaded)
        self.assertIn("Alex Example", uploaded)
        self.assertNotIn("Old Agent", uploaded)

    def test_google_sheets_tracker_writes_headers_when_sheet_is_empty(self) -> None:
        service = FakeSheetsService(first_row=[])
        tracker = GoogleSheetsTracker(
            service=service,
            spreadsheet_id="sheet-123",
            sheet_name="Processed Documents",
        )
        result = _processed_result()

        tracker.append_results([result])

        self.assertEqual(
            service.values.update_calls[0]["body"],
            {"values": [TRACKER_HEADERS]},
        )
        self.assertEqual(len(service.values.append_calls), 1)

    def test_google_sheets_tracker_keeps_existing_header_row(self) -> None:
        service = FakeSheetsService(first_row=[TRACKER_HEADERS])
        tracker = GoogleSheetsTracker(
            service=service,
            spreadsheet_id="sheet-123",
            sheet_name="Processed Documents",
        )

        tracker.append_results([_processed_result()])

        self.assertEqual(service.values.update_calls, [])
        self.assertEqual(len(service.values.append_calls), 1)

    def test_rows_for_results_include_only_agent_folder_and_file(self) -> None:
        result = _processed_result()

        rows = rows_for_results([result], processed_at="2026-07-05T10:30:00")

        self.assertEqual(
            rows,
            [
                [
                    "Alex Example",
                    "Alex Example - Government ID - 2026-07-05.jpeg",
                ]
            ],
        )


def _processed_result() -> RunResult:
    return RunResult(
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


if __name__ == "__main__":
    unittest.main()

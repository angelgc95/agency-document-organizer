from __future__ import annotations

import csv
from io import BytesIO, StringIO
from .runner import RunResult


TRACKER_HEADERS = [
    "Agent / Folder",
    "File",
]


def rows_for_results(
    results: list[RunResult],
    *,
    processed_at: str | None = None,
) -> list[list[str]]:
    return [_row_for_result(result) for result in results]


class GoogleSheetsTracker:
    def __init__(self, *, service, spreadsheet_id: str, sheet_name: str) -> None:
        self.service = service
        self.spreadsheet_id = spreadsheet_id
        self.sheet_name = sheet_name

    def append_results(self, results: list[RunResult]) -> None:
        rows = rows_for_results(results)
        if not rows:
            return
        self._ensure_headers()
        self.service.spreadsheets().values().append(
            spreadsheetId=self.spreadsheet_id,
            range=f"{self.sheet_name}!A1",
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body={"values": rows},
        ).execute()

    def _ensure_headers(self) -> None:
        response = self.service.spreadsheets().values().get(
            spreadsheetId=self.spreadsheet_id,
            range=f"{self.sheet_name}!A1:B1",
        ).execute()
        if response.get("values"):
            return
        self.service.spreadsheets().values().update(
            spreadsheetId=self.spreadsheet_id,
            range=f"{self.sheet_name}!A1:B1",
            valueInputOption="USER_ENTERED",
            body={"values": [TRACKER_HEADERS]},
        ).execute()


class DriveCsvTracker:
    def __init__(self, *, service, spreadsheet_id: str, sheet_name: str) -> None:
        self.service = service
        self.spreadsheet_id = spreadsheet_id
        self.sheet_name = sheet_name

    def append_results(self, results: list[RunResult]) -> None:
        new_rows = rows_for_results(results)
        if not new_rows:
            return

        rows = self._existing_rows()
        if not rows:
            rows = [TRACKER_HEADERS]
        elif rows[0] != TRACKER_HEADERS:
            rows.insert(0, TRACKER_HEADERS)
        existing_identities = {
            _tracked_document_identity(row)
            for row in rows[1:]
            if _tracked_document_identity(row) is not None
        }
        unique_new_rows: list[list[str]] = []
        for row in new_rows:
            identity = _tracked_document_identity(row)
            if identity is not None and identity in existing_identities:
                continue
            unique_new_rows.append(row)
            if identity is not None:
                existing_identities.add(identity)
        if not unique_new_rows:
            return
        rows.extend(unique_new_rows)

        self._upload_rows(rows)

    def replace_results(self, results: list[RunResult], *, processed_at: str | None = None) -> None:
        self._upload_rows([TRACKER_HEADERS, *rows_for_results(results, processed_at=processed_at)])

    def _existing_rows(self) -> list[list[str]]:
        raw = self.service.files().export(
            fileId=self.spreadsheet_id,
            mimeType="text/csv",
        ).execute()
        text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        return list(csv.reader(StringIO(text)))

    def _upload_rows(self, rows: list[list[str]]) -> None:
        from googleapiclient.http import MediaIoBaseUpload

        media = MediaIoBaseUpload(
            BytesIO(_csv_bytes_for_rows(rows)),
            mimetype="text/csv",
            resumable=False,
        )
        self.service.files().update(
            fileId=self.spreadsheet_id,
            media_body=media,
            fields="id",
        ).execute()


def _csv_bytes_for_rows(rows: list[list[str]]) -> bytes:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _row_for_result(result: RunResult) -> list[str]:
    plan = result.plan
    return [
        _tracker_folder_name(result),
        plan.new_name,
    ]


def _tracker_folder_name(result: RunResult) -> str:
    if result.plan.action.startswith("move_to_review"):
        return "AI Bot Review"
    return result.classification.agent_name or "AI Bot Review"


def _tracked_document_identity(row: list[str]) -> tuple[str, str] | None:
    padded = (row + [""] * len(TRACKER_HEADERS))[: len(TRACKER_HEADERS)]
    folder_name = padded[0].strip().casefold()
    new_file = padded[1].strip().casefold()
    if not folder_name or not new_file:
        return None
    return (folder_name, new_file)

from __future__ import annotations

import re
from typing import Protocol

from .core import AgentFolder, Classification, IncomingFile, OrganizationPlan
from .runner import RunResult


class TrackerBackfillDriveClient(Protocol):
    def list_agent_folders(self) -> list[AgentFolder]: ...

    def list_files_in_folder(self, folder_id: str) -> list[IncomingFile]: ...


class TrackerBackfillRunner:
    def __init__(self, *, drive: TrackerBackfillDriveClient) -> None:
        self.drive = drive

    def run(self, *, max_files: int | None = None) -> list[RunResult]:
        return list(self.iter_results(max_files=max_files))

    def iter_results(self, *, max_files: int | None = None):
        processed = 0
        for folder in self.drive.list_agent_folders():
            for file in self.drive.list_files_in_folder(folder.id):
                if max_files is not None and processed >= max_files:
                    return
                processed += 1
                yield _stock_result(folder, file)


def infer_stock_document_type(file_name: str, folder_name: str) -> str:
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", file_name).strip()
    prefix = f"{folder_name} - "
    if stem.casefold().startswith(prefix.casefold()):
        remainder = stem[len(prefix) :]
        parts = remainder.rsplit(" - ", 1)
        if len(parts) == 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}(?: \(\d+\))?", parts[1]):
            document_type = parts[0].strip()
            if document_type:
                return document_type
    return "Document"


def _stock_result(folder: AgentFolder, file: IncomingFile) -> RunResult:
    document_type = infer_stock_document_type(file.name, folder.name)
    return RunResult(
        file=file,
        classification=Classification(
            agent_name=folder.name,
            document_type=document_type,
            confidence=1.0,
        ),
        plan=OrganizationPlan(
            file_id=file.file_id,
            action="track_existing_agent_folder",
            destination_folder_id=folder.id,
            new_name=file.name,
            create_folder_name=None,
            reason="Tracked from current Agent Folders stock.",
        ),
        applied=True,
    )

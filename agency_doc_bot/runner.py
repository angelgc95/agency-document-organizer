from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Protocol

from .core import (
    AgentFolder,
    Classification,
    IncomingFile,
    OrganizationPlan,
    build_plan,
    normalize_agent_name,
    safe_drive_filename,
)


class DriveClient(Protocol):
    def list_incoming_files(self) -> list[IncomingFile]: ...

    def list_agent_folders(self) -> list[AgentFolder]: ...

    def list_files_in_folder(self, folder_id: str) -> list[IncomingFile]: ...

    def read_file_for_classification(self, file: IncomingFile) -> dict[str, object]: ...

    def create_agent_folder(self, name: str) -> AgentFolder: ...

    def rename_and_move_file(
        self,
        file_id: str,
        new_name: str,
        destination_folder_id: str,
        source_folder_id: str,
    ) -> None: ...


class Classifier(Protocol):
    def classify(self, payload: dict[str, object]) -> Classification: ...


@dataclass(frozen=True)
class RunResult:
    file: IncomingFile
    classification: Classification
    plan: OrganizationPlan
    applied: bool


class OrganizerRunner:
    def __init__(
        self,
        *,
        drive: DriveClient,
        classifier: Classifier,
        incoming_folder_id: str,
        agent_root_folder_id: str,
        review_folder_id: str,
        today: str,
        confidence_threshold: float = 0.75,
    ) -> None:
        self.drive = drive
        self.classifier = classifier
        self.incoming_folder_id = incoming_folder_id
        self.agent_root_folder_id = agent_root_folder_id
        self.review_folder_id = review_folder_id
        self.today = today
        self.confidence_threshold = confidence_threshold
        self._created_folder_ids_by_name: dict[str, str] = {}

    def run(self, *, dry_run: bool, max_files: int | None = None) -> list[RunResult]:
        agent_folders = self.drive.list_agent_folders()
        incoming_files = self.drive.list_incoming_files()
        if max_files is not None:
            incoming_files = incoming_files[:max_files]

        results: list[RunResult] = []
        for file in incoming_files:
            classification = self.classifier.classify(self.drive.read_file_for_classification(file))
            plan = build_plan(
                file=file,
                classification=classification,
                existing_agent_folders=agent_folders,
                review_folder_id=self.review_folder_id,
                today=self.today,
                min_confidence=self.confidence_threshold,
            )

            applied = False
            if dry_run:
                _remember_batch_folder(agent_folders, plan, _planned_folder_id(plan.create_folder_name))
            else:
                destination_folder_id = self._ensure_destination_folder(plan)
                plan = replace(plan, destination_folder_id=destination_folder_id)
                if self._destination_has_file(destination_folder_id, plan.new_name):
                    plan = _review_duplicate_plan(plan, self.review_folder_id)
                    destination_folder_id = self.review_folder_id
                self.drive.rename_and_move_file(
                    file_id=file.file_id,
                    new_name=plan.new_name,
                    destination_folder_id=destination_folder_id,
                    source_folder_id=self.incoming_folder_id,
                )
                applied = True
                _remember_batch_folder(agent_folders, plan, destination_folder_id)

            results.append(
                RunResult(
                    file=file,
                    classification=classification,
                    plan=plan,
                    applied=applied,
                )
            )

        return results

    def _ensure_destination_folder(self, plan: OrganizationPlan) -> str:
        if plan.action == "create_agent_folder_and_move":
            if not plan.create_folder_name:
                raise ValueError("Plan requires a folder name.")
            cached_folder_id = self._created_folder_ids_by_name.get(plan.create_folder_name)
            if cached_folder_id:
                return cached_folder_id
            folder = self.drive.create_agent_folder(plan.create_folder_name)
            self._created_folder_ids_by_name[plan.create_folder_name] = folder.id
            return folder.id

        return plan.destination_folder_id

    def _destination_has_file(self, folder_id: str, file_name: str) -> bool:
        return any(file.name == file_name for file in self.drive.list_files_in_folder(folder_id))


def _review_duplicate_plan(plan: OrganizationPlan, review_folder_id: str) -> OrganizationPlan:
    return replace(
        plan,
        action="move_to_review_duplicate_candidate",
        destination_folder_id=review_folder_id,
        new_name=safe_drive_filename(f"Possible duplicate - {plan.new_name}"),
        create_folder_name=None,
        reason="A file with this final name already exists in the target folder.",
    )


def _remember_batch_folder(
    agent_folders: list[AgentFolder],
    plan: OrganizationPlan,
    folder_id: str,
) -> None:
    if plan.action != "create_agent_folder_and_move" or not plan.create_folder_name:
        return
    agent_folders.append(AgentFolder(id=folder_id, name=plan.create_folder_name))


def _planned_folder_id(folder_name: str | None) -> str:
    if not folder_name:
        return ""
    return f"planned:{normalize_agent_name(folder_name).replace(' ', '-')}"

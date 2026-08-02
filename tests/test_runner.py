from __future__ import annotations

import unittest

from agency_doc_bot.core import AgentFolder, Classification, IncomingFile
from agency_doc_bot.runner import OrganizerRunner


class FakeDrive:
    def __init__(self) -> None:
        self.incoming_files = [
            IncomingFile(
                file_id="file-1",
                name="doc1.jpeg",
                mime_type="image/jpeg",
                extension=".jpeg",
            )
        ]
        self.agent_folders = [AgentFolder(id="folder-alex", name="Alex Example")]
        self.files_by_folder: dict[str, list[IncomingFile]] = {}
        self.created_folders: list[tuple[str, str]] = []
        self.updated_files: list[tuple[str, str, str, str]] = []

    def list_incoming_files(self) -> list[IncomingFile]:
        return self.incoming_files

    def list_agent_folders(self) -> list[AgentFolder]:
        return self.agent_folders

    def list_files_in_folder(self, folder_id: str) -> list[IncomingFile]:
        return self.files_by_folder.get(folder_id, [])

    def read_file_for_classification(self, file: IncomingFile) -> dict[str, object]:
        return {"name": file.name, "mime_type": file.mime_type, "text": "Alex Example"}

    def create_agent_folder(self, name: str) -> AgentFolder:
        folder = AgentFolder(id=f"folder-{name.casefold().replace(' ', '-')}", name=name)
        self.created_folders.append((folder.id, folder.name))
        self.agent_folders.append(folder)
        return folder

    def rename_and_move_file(
        self,
        file_id: str,
        new_name: str,
        destination_folder_id: str,
        source_folder_id: str,
    ) -> None:
        self.updated_files.append((file_id, new_name, destination_folder_id, source_folder_id))


class FakeClassifier:
    def __init__(self, result: Classification) -> None:
        self.result = result
        self.calls: list[dict[str, object]] = []

    def classify(self, payload: dict[str, object]) -> Classification:
        self.calls.append(payload)
        return self.result


class SequenceClassifier:
    def __init__(self, results: list[Classification]) -> None:
        self.results = results
        self.calls: list[dict[str, object]] = []

    def classify(self, payload: dict[str, object]) -> Classification:
        self.calls.append(payload)
        return self.results[len(self.calls) - 1]


class RunnerTests(unittest.TestCase):
    def test_dry_run_plans_without_mutating_drive(self) -> None:
        drive = FakeDrive()
        classifier = FakeClassifier(
            Classification(agent_name="Alex Example", document_type="Government ID", confidence=0.91)
        )
        runner = _runner(drive, classifier)

        results = runner.run(dry_run=True)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].plan.action, "move_to_agent")
        self.assertEqual(drive.created_folders, [])
        self.assertEqual(drive.updated_files, [])
        self.assertEqual(len(classifier.calls), 1)

    def test_apply_creates_missing_agent_folder_then_moves_file(self) -> None:
        drive = FakeDrive()
        drive.agent_folders = []
        classifier = FakeClassifier(
            Classification(agent_name="Morgan Sample Person", document_type="Resident health license", confidence=0.86)
        )
        runner = _runner(drive, classifier)

        results = runner.run(dry_run=False)

        self.assertEqual(results[0].plan.action, "create_agent_folder_and_move")
        self.assertEqual(drive.created_folders, [("folder-morgan-sample-person", "Morgan Sample Person")])
        self.assertEqual(
            drive.updated_files,
            [
                (
                    "file-1",
                    "Morgan Sample Person - Resident health license - 2026-06-28.jpeg",
                    "folder-morgan-sample-person",
                    "incoming",
                )
            ],
        )

    def test_low_confidence_document_moves_to_review(self) -> None:
        drive = FakeDrive()
        classifier = FakeClassifier(
            Classification(agent_name="Alex", document_type="Government ID", confidence=0.50)
        )
        runner = _runner(drive, classifier)

        results = runner.run(dry_run=False)

        self.assertEqual(results[0].plan.action, "move_to_review")
        self.assertEqual(
            drive.updated_files,
            [
                (
                    "file-1",
                    "Unknown owner - Government ID - 2026-06-28.jpeg",
                    "review",
                    "incoming",
                )
            ],
        )

    def test_existing_final_filename_moves_to_review_as_possible_duplicate(self) -> None:
        drive = FakeDrive()
        drive.files_by_folder["folder-alex"] = [
            IncomingFile(
                file_id="stored",
                name="Alex Example - Government ID - 2026-06-28.jpeg",
                mime_type="image/jpeg",
                extension=".jpeg",
            )
        ]
        classifier = FakeClassifier(
            Classification(agent_name="Alex Example", document_type="Government ID", confidence=0.91)
        )
        runner = _runner(drive, classifier)

        results = runner.run(dry_run=False)

        self.assertEqual(results[0].plan.action, "move_to_review_duplicate_candidate")
        self.assertEqual(
            drive.updated_files,
            [
                (
                    "file-1",
                    "Possible duplicate - Alex Example - Government ID - 2026-06-28.jpeg",
                    "review",
                    "incoming",
                )
            ],
        )

    def test_max_files_limits_normal_run(self) -> None:
        drive = FakeDrive()
        drive.incoming_files = [
            IncomingFile(file_id="one", name="one.jpeg", mime_type="image/jpeg", extension=".jpeg"),
            IncomingFile(file_id="two", name="two.jpeg", mime_type="image/jpeg", extension=".jpeg"),
        ]
        classifier = SequenceClassifier(
            [
                Classification(agent_name="Alex Example", document_type="Government ID", confidence=0.91),
                Classification(agent_name="Morgan Sample", document_type="Government ID", confidence=0.91),
            ]
        )
        runner = _runner(drive, classifier)

        results = runner.run(dry_run=True, max_files=1)

        self.assertEqual(len(results), 1)
        self.assertEqual(len(classifier.calls), 1)


def _runner(drive: FakeDrive, classifier) -> OrganizerRunner:
    return OrganizerRunner(
        drive=drive,
        classifier=classifier,
        incoming_folder_id="incoming",
        agent_root_folder_id="agents",
        review_folder_id="review",
        today="2026-06-28",
    )


if __name__ == "__main__":
    unittest.main()

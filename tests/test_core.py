from __future__ import annotations

import unittest

from agency_doc_bot.core import (
    AgentFolder,
    Classification,
    IncomingFile,
    build_plan,
    normalize_agent_name,
    safe_drive_filename,
)


class CoreWorkflowTests(unittest.TestCase):
    def test_routes_confident_match_to_existing_agent_folder(self) -> None:
        file = IncomingFile(
            file_id="file-1",
            name="doc1.jpeg",
            mime_type="image/jpeg",
            extension=".jpeg",
        )
        classification = Classification(
            agent_name="Alex Example",
            document_type="Government ID",
            confidence=0.92,
        )
        folders = [
            AgentFolder(id="folder-alex", name="Alex Example"),
            AgentFolder(id="folder-taylor", name="Taylor Placeholder Person Record"),
        ]

        plan = build_plan(
            file=file,
            classification=classification,
            existing_agent_folders=folders,
            review_folder_id="review",
            today="2026-06-28",
        )

        self.assertEqual(plan.action, "move_to_agent")
        self.assertEqual(plan.destination_folder_id, "folder-alex")
        self.assertIsNone(plan.create_folder_name)
        self.assertEqual(plan.new_name, "Alex Example - Government ID - 2026-06-28.jpeg")

    def test_creates_agent_folder_for_confident_new_agent(self) -> None:
        file = IncomingFile(
            file_id="file-2",
            name="new.pdf",
            mime_type="application/pdf",
            extension=".pdf",
        )
        classification = Classification(
            agent_name="Morgan Sample Person",
            document_type="Resident health license",
            confidence=0.88,
        )

        plan = build_plan(
            file=file,
            classification=classification,
            existing_agent_folders=[],
            review_folder_id="review",
            today="2026-06-28",
        )

        self.assertEqual(plan.action, "create_agent_folder_and_move")
        self.assertEqual(plan.destination_folder_id, "")
        self.assertEqual(plan.create_folder_name, "Morgan Sample Person")
        self.assertEqual(plan.new_name, "Morgan Sample Person - Resident health license - 2026-06-28.pdf")

    def test_routes_to_existing_folder_when_three_name_tokens_overlap(self) -> None:
        file = IncomingFile(
            file_id="file-2",
            name="new.pdf",
            mime_type="application/pdf",
            extension=".pdf",
        )
        classification = Classification(
            agent_name="Jordan Placeholder Persons Sample",
            document_type="Government ID",
            confidence=0.86,
        )

        plan = build_plan(
            file=file,
            classification=classification,
            existing_agent_folders=[AgentFolder(id="folder-jordan", name="Jordan P Placeholder Person")],
            review_folder_id="review",
            today="2026-06-28",
        )

        self.assertEqual(plan.action, "move_to_agent")
        self.assertEqual(plan.destination_folder_id, "folder-jordan")
        self.assertEqual(plan.new_name, "Jordan P Placeholder Person - Government ID - 2026-06-28.pdf")

    def test_routes_lower_confidence_document_to_strong_owner_folder_match(self) -> None:
        file = IncomingFile(
            file_id="file-2",
            name="new.pdf",
            mime_type="application/pdf",
            extension=".pdf",
        )
        classification = Classification(
            agent_name="Jordan Placeholder Persons Sample",
            document_type="Government ID",
            confidence=0.68,
        )

        plan = build_plan(
            file=file,
            classification=classification,
            existing_agent_folders=[AgentFolder(id="folder-jordan", name="Jordan P Placeholder Person")],
            review_folder_id="review",
            today="2026-06-28",
        )

        self.assertEqual(plan.action, "move_to_agent")
        self.assertEqual(plan.destination_folder_id, "folder-jordan")

    def test_low_confidence_goes_to_review_with_unknown_owner_name(self) -> None:
        file = IncomingFile(
            file_id="file-3",
            name="scan.png",
            mime_type="image/png",
            extension=".png",
        )
        classification = Classification(
            agent_name="Alex",
            document_type="Government ID",
            confidence=0.54,
        )

        plan = build_plan(
            file=file,
            classification=classification,
            existing_agent_folders=[AgentFolder(id="folder-alex", name="Alex Example")],
            review_folder_id="review",
            today="2026-06-28",
        )

        self.assertEqual(plan.action, "move_to_review")
        self.assertEqual(plan.destination_folder_id, "review")
        self.assertEqual(plan.new_name, "Unknown owner - Government ID - 2026-06-28.png")

    def test_back_side_document_type_is_named_with_back_side(self) -> None:
        file = IncomingFile(
            file_id="file-4",
            name="ead-back.jpeg",
            mime_type="image/jpeg",
            extension=".jpeg",
        )
        classification = Classification(
            agent_name="Alex Example",
            document_type="Work authorization legal status proof back side",
            confidence=0.91,
        )

        plan = build_plan(
            file=file,
            classification=classification,
            existing_agent_folders=[AgentFolder(id="folder-alex", name="Alex Example")],
            review_folder_id="review",
            today="2026-06-28",
        )

        self.assertEqual(
            plan.new_name,
            "Alex Example - Work authorization legal status proof back side - 2026-06-28.jpeg",
        )

    def test_filename_sanitizer_removes_drive_unsafe_characters(self) -> None:
        self.assertEqual(
            safe_drive_filename('Alex/Example: "Government ID"?.jpeg'),
            "Alex-Example - Government ID.jpeg",
        )

    def test_agent_name_normalization_handles_spacing_and_case(self) -> None:
        self.assertEqual(normalize_agent_name("  alex   EXAMPLE "), "alex example")


if __name__ == "__main__":
    unittest.main()

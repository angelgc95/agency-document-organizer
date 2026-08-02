from __future__ import annotations

import base64
from email.message import EmailMessage

from .runner import RunResult


def build_bulk_email(results: list[RunResult], *, recipient: str) -> dict[str, str]:
    count = len(results)
    subject = f"Agency document bot processed {count} {'document' if count == 1 else 'documents'}"
    lines = [
        f"Organized {count} {'document' if count == 1 else 'documents'}.",
        "Incoming Documents is now empty.",
        "",
        "Documents:",
    ]
    for result in results:
        lines.append(
            "- "
            f"{_folder_name(result)} | "
            f"{result.plan.new_name}"
        )
    return {
        "to": recipient,
        "subject": subject,
        "body": "\n".join(lines),
    }


class GmailNotifier:
    def __init__(self, *, service, recipient: str) -> None:
        self.service = service
        self.recipient = recipient

    def send_bulk_summary(self, results: list[RunResult]) -> None:
        email = build_bulk_email(results, recipient=self.recipient)
        message = EmailMessage()
        message["To"] = email["to"]
        message["Subject"] = email["subject"]
        message.set_content(email["body"])
        encoded = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        self.service.users().messages().send(
            userId="me",
            body={"raw": encoded},
        ).execute()


def _folder_name(result: RunResult) -> str:
    if result.plan.action.startswith("move_to_review"):
        return "AI Bot Review"
    return result.classification.agent_name or "AI Bot Review"

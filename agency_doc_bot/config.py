from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DriveConfig:
    incoming_folder_id: str
    agent_root_folder_id: str
    review_folder_id: str


@dataclass(frozen=True)
class OpenAIConfig:
    model: str


@dataclass(frozen=True)
class ClassificationConfig:
    confidence_threshold: float


@dataclass(frozen=True)
class TrackerConfig:
    spreadsheet_id: str
    sheet_name: str


@dataclass(frozen=True)
class NotificationConfig:
    recipient_email: str


@dataclass(frozen=True)
class AppConfig:
    drive: DriveConfig
    openai: OpenAIConfig
    classification: ClassificationConfig
    tracker: TrackerConfig
    notification: NotificationConfig


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    with config_path.open("rb") as file:
        raw = tomllib.load(file)

    drive = raw.get("drive", {})
    openai = raw.get("openai", {})
    classification = raw.get("classification", {})
    tracker = raw.get("tracker", {})
    notification = raw.get("notification", {})

    return AppConfig(
        drive=DriveConfig(
            incoming_folder_id=_required_string(drive, "incoming_folder_id"),
            agent_root_folder_id=_required_string(drive, "agent_root_folder_id"),
            review_folder_id=_required_string(drive, "review_folder_id"),
        ),
        openai=OpenAIConfig(
            model=str(openai.get("model", "gpt-5-mini")),
        ),
        classification=ClassificationConfig(
            confidence_threshold=float(classification.get("confidence_threshold", 0.75)),
        ),
        tracker=TrackerConfig(
            spreadsheet_id=str(tracker.get("spreadsheet_id", "")).strip(),
            sheet_name=str(tracker.get("sheet_name", "Processed Documents")).strip()
            or "Processed Documents",
        ),
        notification=NotificationConfig(
            recipient_email=str(notification.get("recipient_email", "")).strip(),
        ),
    )


def _required_string(section: dict[str, object], key: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing required config value: {key}")
    return value.strip()

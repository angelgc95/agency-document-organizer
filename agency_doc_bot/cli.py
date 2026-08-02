from __future__ import annotations

import argparse
import os
from datetime import date
from pathlib import Path

from .bulk import BulkPostProcessor, BulkSummary
from .config import load_config
from .google_drive_client import (
    DRIVE_SCOPES,
    GMAIL_SEND_SCOPES,
    GoogleDriveClient,
    build_google_service,
)
from .notifier import GmailNotifier
from .openai_classifier import OpenAIClassifier
from .runner import OrganizerRunner, RunResult
from .tracker import DriveCsvTracker
from .tracker_backfill import TrackerBackfillRunner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Organize agency documents from Google Drive.")
    parser.add_argument("--config", default="config.toml", help="Path to config TOML.")
    parser.add_argument("--apply", action="store_true", help="Move/rename files. Default is dry run.")
    parser.add_argument(
        "--rebuild-tracker",
        action="store_true",
        help="Replace the configured Google Sheets tracker with current Agent Folders stock.",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=None,
        help="Maximum files to process for a run, useful for staged testing.",
    )
    parser.add_argument("--env-file", default=".env.local", help="Local env file to load.")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print owner, document type, confidence, and routing reason.",
    )
    args = parser.parse_args(argv)

    _load_env_file(Path(args.env_file))
    config_path = Path(args.config)
    config = load_config(config_path)
    client_secret_file = os.environ.get("GOOGLE_CLIENT_SECRET_FILE")
    if not client_secret_file:
        raise RuntimeError("Set GOOGLE_CLIENT_SECRET_FILE in .env.local or the environment.")
    token_file = os.environ.get("GOOGLE_TOKEN_FILE", "google-token.json")

    drive = GoogleDriveClient(
        incoming_folder_id=config.drive.incoming_folder_id,
        agent_root_folder_id=config.drive.agent_root_folder_id,
        client_secret_file=client_secret_file,
        token_file=token_file,
    )
    classifier = OpenAIClassifier(model=config.openai.model)

    if args.rebuild_tracker:
        tracker = _build_tracker(config, client_secret_file, token_file)
        if tracker is None:
            raise RuntimeError("Set tracker.spreadsheet_id in config before rebuilding tracker.")

        tracker_backfill_runner = TrackerBackfillRunner(drive=drive)
        results = tracker_backfill_runner.run(max_files=args.max_files)
        tracker.replace_results(results)
        for result in results:
            print(format_tracker_stock_result(result), flush=True)
        print(f"[TRACKER REBUILD] tracked={len(results)}")
        return 0

    runner = OrganizerRunner(
        drive=drive,
        classifier=classifier,
        incoming_folder_id=config.drive.incoming_folder_id,
        agent_root_folder_id=config.drive.agent_root_folder_id,
        review_folder_id=config.drive.review_folder_id,
        today=date.today().isoformat(),
        confidence_threshold=config.classification.confidence_threshold,
    )

    results = runner.run(dry_run=not args.apply, max_files=args.max_files)
    if not results:
        print("No incoming files found.")
        return 0

    for result in results:
        print(format_result(result, verbose=args.verbose))
    if args.apply:
        incoming_remaining = len(drive.list_incoming_files())
        tracker = _build_tracker(config, client_secret_file, token_file)
        notifier = _build_notifier(config, client_secret_file, token_file)
        summary = BulkPostProcessor(tracker=tracker, notifier=notifier).finalize(
            results,
            dry_run=False,
            incoming_remaining=incoming_remaining,
        )
        print(format_bulk_summary(summary))
    return 0


def format_bulk_summary(summary: BulkSummary) -> str:
    return (
        "[BULK] "
        f"processed={summary.processed_count} "
        f"tracked={summary.tracked_count} "
        f"notification={summary.notification_status} "
        f"incoming_remaining={summary.incoming_remaining}"
    )


def format_tracker_stock_result(result: RunResult) -> str:
    return (
        f"[TRACKED] {result.classification.agent_name} / {result.file.name} -> "
        f"{result.classification.document_type or 'Document'}"
    )


def format_result(result: RunResult, *, verbose: bool = False) -> str:
    prefix = "[APPLIED]" if result.applied else "[DRY RUN]"
    summary = f"{prefix} {result.file.name} -> {result.plan.action} -> {result.plan.new_name}"
    if not verbose:
        return summary

    diagnostics = [
        summary,
        f"  detected_owner: {result.classification.agent_name or 'Unknown'}",
        f"  document_type: {result.classification.document_type or 'Unknown'}",
        f"  confidence: {result.classification.confidence:.2f}",
        f"  reason: {result.plan.reason}",
    ]
    return "\n".join(diagnostics)


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _build_tracker(config, client_secret_file: str, token_file: str):
    if not config.tracker.spreadsheet_id:
        return None
    service = build_google_service(
        api_name="drive",
        api_version="v3",
        client_secret_file=client_secret_file,
        token_file=token_file,
        scopes=DRIVE_SCOPES,
    )
    return DriveCsvTracker(
        service=service,
        spreadsheet_id=config.tracker.spreadsheet_id,
        sheet_name=config.tracker.sheet_name,
    )


def _build_notifier(config, client_secret_file: str, token_file: str):
    if not config.notification.recipient_email:
        return None
    service = build_google_service(
        api_name="gmail",
        api_version="v1",
        client_secret_file=client_secret_file,
        token_file=token_file,
        scopes=[*DRIVE_SCOPES, *GMAIL_SEND_SCOPES],
    )
    return GmailNotifier(
        service=service,
        recipient=config.notification.recipient_email,
    )

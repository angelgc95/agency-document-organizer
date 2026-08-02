from __future__ import annotations

import os
import re
from io import BytesIO
from pathlib import Path

from agency_doc_bot.cli import _load_env_file
from agency_doc_bot.google_drive_client import DRIVE_SCOPES, build_google_service
from agency_doc_bot.tracker import TRACKER_HEADERS, _csv_bytes_for_rows


CONFIG_PATH = Path(os.environ.get("AGENCY_DOC_BOT_CONFIG", "config.toml"))
TRACKER_TITLE = "Document Processing Tracker"


def main() -> int:
    _load_env_file(Path(".env.local"))
    client_secret_file = os.environ.get("GOOGLE_CLIENT_SECRET_FILE")
    if not client_secret_file:
        raise RuntimeError("Set GOOGLE_CLIENT_SECRET_FILE in .env.local or the environment.")

    token_file = os.environ.get("GOOGLE_TOKEN_FILE", "google-token.json")
    service = build_google_service(
        api_name="drive",
        api_version="v3",
        client_secret_file=client_secret_file,
        token_file=token_file,
        scopes=DRIVE_SCOPES,
    )

    from googleapiclient.http import MediaIoBaseUpload

    media = MediaIoBaseUpload(
        BytesIO(_csv_bytes_for_rows([TRACKER_HEADERS])),
        mimetype="text/csv",
        resumable=False,
    )
    spreadsheet = service.files().create(
        body={
            "name": TRACKER_TITLE,
            "mimeType": "application/vnd.google-apps.spreadsheet",
        },
        media_body=media,
        fields="id,webViewLink",
    ).execute()
    spreadsheet_id = spreadsheet["id"]
    _update_config_tracker_id(CONFIG_PATH, spreadsheet_id)

    print(spreadsheet["webViewLink"])
    return 0


def _update_config_tracker_id(path: Path, spreadsheet_id: str) -> None:
    raw = path.read_text(encoding="utf-8")
    updated = re.sub(
        r'(?m)^(spreadsheet_id\s*=\s*)".*"$',
        rf'\1"{spreadsheet_id}"',
        raw,
        count=1,
    )
    if updated == raw:
        raise RuntimeError("Could not find tracker.spreadsheet_id in config.")
    path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())

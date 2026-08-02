from __future__ import annotations

import io
import json
import mimetypes
from pathlib import Path
from typing import Any

from .core import AgentFolder, IncomingFile


DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]
SHEETS_SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
GMAIL_SEND_SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
GOOGLE_DOC_MIME_PREFIX = "application/vnd.google-apps."


def incoming_file_from_metadata(metadata: dict[str, Any]) -> IncomingFile:
    name = str(metadata.get("name", "document"))
    mime_type = str(metadata.get("mimeType", "application/octet-stream"))
    extension = Path(name).suffix or _extension_from_mime_type(mime_type)
    return IncomingFile(
        file_id=str(metadata["id"]),
        name=name,
        mime_type=mime_type,
        extension=extension,
        checksum=str(metadata.get("md5Checksum", "") or ""),
    )


class GoogleDriveClient:
    def __init__(
        self,
        *,
        incoming_folder_id: str,
        agent_root_folder_id: str,
        client_secret_file: str,
        token_file: str,
    ) -> None:
        self.incoming_folder_id = incoming_folder_id
        self.agent_root_folder_id = agent_root_folder_id
        self.service = _build_drive_service(client_secret_file, token_file)

    def list_incoming_files(self) -> list[IncomingFile]:
        query = (
            f"'{self.incoming_folder_id}' in parents and trashed = false "
            f"and mimeType != '{FOLDER_MIME_TYPE}'"
        )
        files = self._list_files(query)
        return [incoming_file_from_metadata(file) for file in files]

    def list_agent_folders(self) -> list[AgentFolder]:
        query = (
            f"'{self.agent_root_folder_id}' in parents and trashed = false "
            f"and mimeType = '{FOLDER_MIME_TYPE}'"
        )
        files = self._list_files(query)
        return [AgentFolder(id=str(file["id"]), name=str(file["name"])) for file in files]

    def list_files_in_folder(self, folder_id: str) -> list[IncomingFile]:
        query = (
            f"'{folder_id}' in parents and trashed = false "
            f"and mimeType != '{FOLDER_MIME_TYPE}'"
        )
        files = self._list_files(query)
        return [incoming_file_from_metadata(file) for file in files]

    def read_file_for_classification(self, file: IncomingFile) -> dict[str, object]:
        metadata = (
            self.service.files()
            .get(fileId=file.file_id, fields="id,name,mimeType")
            .execute()
        )
        mime_type = str(metadata.get("mimeType", file.mime_type))
        name = str(metadata.get("name", file.name))

        if mime_type.startswith(GOOGLE_DOC_MIME_PREFIX):
            text = self._export_google_workspace_file(file.file_id, mime_type)
            return {"name": name, "mime_type": "text/plain", "text": text}

        return {
            "name": name,
            "mime_type": mime_type,
            "bytes": self._download_file(file.file_id),
        }

    def create_agent_folder(self, name: str) -> AgentFolder:
        metadata = {
            "name": name,
            "mimeType": FOLDER_MIME_TYPE,
            "parents": [self.agent_root_folder_id],
        }
        created = (
            self.service.files()
            .create(body=metadata, fields="id,name")
            .execute()
        )
        return AgentFolder(id=str(created["id"]), name=str(created["name"]))

    def rename_and_move_file(
        self,
        file_id: str,
        new_name: str,
        destination_folder_id: str,
        source_folder_id: str,
    ) -> None:
        (
            self.service.files()
            .update(
                fileId=file_id,
                body={"name": new_name},
                addParents=destination_folder_id,
                removeParents=source_folder_id,
                fields="id,name,parents",
            )
            .execute()
        )

    def trash_file(self, file_id: str) -> None:
        (
            self.service.files()
            .update(
                fileId=file_id,
                body={"trashed": True},
                fields="id,trashed",
            )
            .execute()
        )

    def _list_files(self, query: str) -> list[dict[str, Any]]:
        files: list[dict[str, Any]] = []
        page_token = None
        while True:
            response = (
                self.service.files()
                .list(
                    q=query,
                    fields="nextPageToken, files(id,name,mimeType,md5Checksum)",
                    pageToken=page_token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )
            files.extend(response.get("files", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                return files

    def _download_file(self, file_id: str) -> bytes:
        from googleapiclient.http import MediaIoBaseDownload

        request = self.service.files().get_media(fileId=file_id)
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        return buffer.getvalue()

    def _export_google_workspace_file(self, file_id: str, mime_type: str) -> str:
        export_mime_type = _export_mime_type(mime_type)
        if export_mime_type is None:
            return ""
        raw = self.service.files().export(fileId=file_id, mimeType=export_mime_type).execute()
        if isinstance(raw, bytes):
            return raw.decode("utf-8", errors="replace")
        return str(raw)


def _build_drive_service(client_secret_file: str, token_file: str):
    return build_google_service(
        api_name="drive",
        api_version="v3",
        client_secret_file=client_secret_file,
        token_file=token_file,
        scopes=DRIVE_SCOPES,
    )


def build_google_service(
    *,
    api_name: str,
    api_version: str,
    client_secret_file: str,
    token_file: str,
    scopes: list[str],
):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    token_path = Path(token_file)
    if token_path.exists():
        if _token_file_has_scopes(token_path, scopes):
            creds = Credentials.from_authorized_user_file(str(token_path), scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(client_secret_file, scopes)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build(api_name, api_version, credentials=creds)


def _token_file_has_scopes(token_path: Path, scopes: list[str]) -> bool:
    try:
        raw = json.loads(token_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    existing_scopes = set(raw.get("scopes") or [])
    return set(scopes).issubset(existing_scopes)


def _extension_from_mime_type(mime_type: str) -> str:
    guessed = mimetypes.guess_extension(mime_type)
    return guessed or ".bin"


def _export_mime_type(mime_type: str) -> str | None:
    if mime_type == "application/vnd.google-apps.document":
        return "text/plain"
    if mime_type == "application/vnd.google-apps.spreadsheet":
        return "text/csv"
    if mime_type == "application/vnd.google-apps.presentation":
        return "text/plain"
    return None

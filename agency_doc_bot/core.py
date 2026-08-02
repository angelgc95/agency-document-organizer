from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher


MIN_CONFIDENCE = 0.75
OWNER_MATCH_MIN_CONFIDENCE = 0.60


@dataclass(frozen=True)
class IncomingFile:
    file_id: str
    name: str
    mime_type: str
    extension: str
    checksum: str = ""


@dataclass(frozen=True)
class AgentFolder:
    id: str
    name: str


@dataclass(frozen=True)
class Classification:
    agent_name: str
    document_type: str
    confidence: float


@dataclass(frozen=True)
class OrganizationPlan:
    file_id: str
    action: str
    destination_folder_id: str
    new_name: str
    create_folder_name: str | None
    reason: str


def normalize_agent_name(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def display_agent_name(value: str) -> str:
    return " ".join(part.capitalize() for part in value.strip().split())


def safe_drive_filename(value: str) -> str:
    cleaned = value.replace("/", "-").replace("\\", "-")
    cleaned = cleaned.replace(":", " - ")
    cleaned = re.sub(r'["*?<>|]+', " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\s+-\s+", " - ", cleaned)
    cleaned = re.sub(r"\s+(\.[A-Za-z0-9]+)$", r"\1", cleaned)
    return cleaned


def build_plan(
    *,
    file: IncomingFile,
    classification: Classification,
    existing_agent_folders: list[AgentFolder],
    review_folder_id: str,
    today: str,
    min_confidence: float = MIN_CONFIDENCE,
) -> OrganizationPlan:
    agent_name = display_agent_name(classification.agent_name)
    document_type = _document_type_for_filename(classification)
    matched_folder = _find_matching_folder(agent_name, existing_agent_folders)

    if not _is_confident(classification, min_confidence):
        strong_owner_match = _find_strong_token_overlap_folder(agent_name, existing_agent_folders)
        if (
            strong_owner_match is not None
            and classification.confidence >= OWNER_MATCH_MIN_CONFIDENCE
            and bool(normalize_agent_name(agent_name))
            and bool(document_type)
        ):
            return OrganizationPlan(
                file_id=file.file_id,
                action="move_to_agent",
                destination_folder_id=strong_owner_match.id,
                new_name=_make_filename(strong_owner_match.name, document_type, today, file.extension),
                create_folder_name=None,
                reason="Matched an existing agent folder by strong owner-name overlap.",
            )
        return OrganizationPlan(
            file_id=file.file_id,
            action="move_to_review",
            destination_folder_id=review_folder_id,
            new_name=_make_filename("Unknown owner", document_type, today, file.extension),
            create_folder_name=None,
            reason="Classification confidence is below the configured threshold.",
        )

    if matched_folder is not None:
        return OrganizationPlan(
            file_id=file.file_id,
            action="move_to_agent",
            destination_folder_id=matched_folder.id,
            new_name=_make_filename(matched_folder.name, document_type, today, file.extension),
            create_folder_name=None,
            reason="Matched an existing agent folder.",
        )

    return OrganizationPlan(
        file_id=file.file_id,
        action="create_agent_folder_and_move",
        destination_folder_id="",
        new_name=_make_filename(agent_name, document_type, today, file.extension),
        create_folder_name=agent_name,
        reason="No existing agent folder matched the confident classification.",
    )


def _is_confident(classification: Classification, min_confidence: float) -> bool:
    return (
        classification.confidence >= min_confidence
        and bool(normalize_agent_name(classification.agent_name))
        and bool(_clean_document_type(classification.document_type))
    )


def _find_matching_folder(agent_name: str, folders: list[AgentFolder]) -> AgentFolder | None:
    normalized_agent = normalize_agent_name(agent_name)
    for folder in folders:
        if normalize_agent_name(folder.name) == normalized_agent:
            return folder

    strong_token_match = _find_strong_token_overlap_folder(agent_name, folders)
    if strong_token_match is not None:
        return strong_token_match

    for folder in folders:
        folder_name = normalize_agent_name(folder.name)
        score = SequenceMatcher(None, normalized_agent, folder_name).ratio()
        if score >= 0.92:
            return folder

    return None


def _find_strong_token_overlap_folder(
    agent_name: str,
    folders: list[AgentFolder],
) -> AgentFolder | None:
    normalized_agent = normalize_agent_name(agent_name)
    for folder in folders:
        folder_name = normalize_agent_name(folder.name)
        if _has_strong_token_overlap(normalized_agent, folder_name):
            return folder
    return None


def _has_strong_token_overlap(agent_name: str, folder_name: str) -> bool:
    agent_tokens = _meaningful_name_tokens(agent_name)
    folder_tokens = _meaningful_name_tokens(folder_name)
    if len(agent_tokens) < 3 or len(folder_tokens) < 3:
        return False

    shared_count = _count_similar_name_tokens(agent_tokens, folder_tokens)
    return shared_count >= 3 and shared_count / min(
        len(agent_tokens),
        len(folder_tokens),
    ) >= 0.75


def _meaningful_name_tokens(value: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", normalize_agent_name(value))
        if len(token) > 1
    }


def _count_similar_name_tokens(agent_tokens: set[str], folder_tokens: set[str]) -> int:
    remaining_folder_tokens = set(folder_tokens)
    unmatched_agent_tokens: list[str] = []
    shared_count = 0

    for token in agent_tokens:
        if token in remaining_folder_tokens:
            remaining_folder_tokens.remove(token)
            shared_count += 1
        else:
            unmatched_agent_tokens.append(token)

    for token in unmatched_agent_tokens:
        best_match = _best_similar_token(token, remaining_folder_tokens)
        if best_match is None:
            continue
        remaining_folder_tokens.remove(best_match)
        shared_count += 1

    return shared_count


def _best_similar_token(token: str, candidates: set[str]) -> str | None:
    best_candidate = None
    best_score = 0.0
    for candidate in candidates:
        if min(len(token), len(candidate)) < 5:
            continue
        score = SequenceMatcher(None, token, candidate).ratio()
        if score > best_score:
            best_candidate = candidate
            best_score = score
    if best_score >= 0.88:
        return best_candidate
    return None


def _clean_document_type(value: str) -> str:
    cleaned = " ".join(value.strip().split())
    return cleaned or "Document"


def _document_type_for_filename(classification: Classification) -> str:
    return _clean_document_type(classification.document_type)


def _make_filename(agent_name: str, document_type: str, today: str, extension: str) -> str:
    suffix = extension if extension.startswith(".") else f".{extension}"
    return safe_drive_filename(f"{agent_name} - {document_type} - {today}{suffix}")

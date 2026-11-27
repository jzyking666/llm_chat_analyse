from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ..models import Conversation, normalize_content, parse_datetime, stable_id
from .base import Connector


class ChatGPTExportConnector(Connector):
    name = "chatgpt-export"
    description = "ChatGPT conversations.json export files."
    suffixes = {".json"}

    def can_handle(self, path: Path) -> bool:
        if path.suffix.lower() != ".json":
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return False
        return (isinstance(data, dict) and isinstance(data.get('mapping'), dict)) or (isinstance(data, list) and any(isinstance(item, dict) and "mapping" in item for item in data[:5]))

    def import_path(self, path: Path) -> list[Conversation]:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and isinstance(data.get('mapping'), dict):
            data = [data]
        if not isinstance(data, list):
            raise ValueError(f"{path} is not a ChatGPT conversations.json list")
        conversations: list[Conversation] = []
        for index, item in enumerate(data):
            if not isinstance(item, dict) or "mapping" not in item:
                continue
            conversations.append(_conversation_from_export_item(path, item, index))
        return conversations


def _conversation_from_export_item(path: Path, item: dict[str, Any], index: int) -> Conversation:
    title = str(item.get("title") or f"ChatGPT conversation {index + 1}")
    conversation_id = str(item.get("id") or stable_id("chatgpt", title, index))
    conversation = Conversation(
        id=conversation_id,
        title=title,
        platform="chatgpt",
        source_path=str(path),
        metadata={
            "create_time": _iso_or_none(item.get("create_time")),
            "update_time": _iso_or_none(item.get("update_time")),
        },
    )

    messages = []
    mapping = item.get("mapping") or {}
    if isinstance(mapping, dict):
        for node in mapping.values():
            if not isinstance(node, dict):
                continue
            message = node.get("message")
            if not isinstance(message, dict):
                continue
            content = _extract_chatgpt_content(message)
            if not content:
                continue
            author = message.get("author") or {}
            metadata = message.get("metadata") if isinstance(message.get("metadata"), dict) else {}
            messages.append(
                {
                    "id": str(message['id']) if message.get('id') else None,
                    "role": (author or {}).get("role") or "user",
                    "content": content,
                    "created_at": message.get("create_time"),
                    "model": metadata.get("model_slug") or metadata.get("default_model_slug"),
                    "metadata": {
                        "content_type": (message.get("content") or {}).get("content_type"),
                        "status": message.get("status"),
                        "role_inferred": not bool(author.get("role")),
                    },
                }
            )

    fallback_time = parse_datetime(item.get("create_time"))
    messages.sort(key=lambda message: parse_datetime(message.get("created_at")) or fallback_time or datetime.min)
    for message in messages:
        conversation.add_message(**message)
    return conversation


def _extract_chatgpt_content(message: dict[str, Any]) -> str:
    content = message.get("content")
    if not isinstance(content, dict):
        return normalize_content(content)
    content_type = content.get("content_type")
    if content_type in {None, "text", "multimodal_text"}:
        return normalize_content(content.get("parts"))
    if content_type == "code":
        return normalize_content(content.get("text") or content.get("parts"))
    return normalize_content(content.get("text") or content.get("parts"))


def _iso_or_none(value: Any) -> str | None:
    parsed = parse_datetime(value)
    if parsed is None:
        return None
    return parsed.isoformat(timespec="seconds")

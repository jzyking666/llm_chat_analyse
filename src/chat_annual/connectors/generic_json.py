from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import Conversation, Message, normalize_content, stable_id
from .base import Connector


class GenericJsonConnector(Connector):
    name = "generic-json"
    description = "Generic JSON conversations or message lists."
    suffixes = {".json"}

    def can_handle(self, path: Path) -> bool:
        if not super().can_handle(path):
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return False
        return not _looks_like_chatgpt_export(data)

    def import_path(self, path: Path) -> list[Conversation]:
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_conversations = _extract_conversation_items(data)
        if raw_conversations is None:
            messages = _extract_message_items(data)
            if messages is None:
                raise ValueError(f"{path} does not look like a supported generic JSON chat file")
            return [_conversation_from_messages(path, messages)]
        return [_conversation_from_item(path, item, index) for index, item in enumerate(raw_conversations)]


def _looks_like_chatgpt_export(data: Any) -> bool:
    return isinstance(data, list) and any(isinstance(item, dict) and "mapping" in item for item in data[:3])


def _extract_conversation_items(data: Any) -> list[Any] | None:
    if isinstance(data, dict):
        for key in ("conversations", "chats", "threads"):
            value = data.get(key)
            if isinstance(value, list):
                return value
        if isinstance(data.get("messages"), list):
            return [data]
    if isinstance(data, list) and data and all(isinstance(item, dict) and "messages" in item for item in data):
        return data
    return None


def _extract_message_items(data: Any) -> list[Any] | None:
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        if any(_message_content(item) for item in data):
            return data
    return None


def _conversation_from_item(path: Path, item: Any, index: int) -> Conversation:
    if not isinstance(item, dict):
        raise ValueError(f"Conversation #{index + 1} in {path} is not an object")

    platform = str(item.get("platform") or item.get("provider") or "unknown")
    title = str(item.get("title") or item.get("name") or f"Conversation {index + 1}")
    conversation_id = str(item.get("id") or item.get("conversation_id") or stable_id(path, index, title))
    conversation = Conversation(
        id=conversation_id,
        title=title,
        platform=platform,
        source_path=str(path),
        metadata={key: value for key, value in item.items() if key not in {"messages", "id", "title", "platform"}},
    )
    for message in item.get("messages") or []:
        if isinstance(message, dict):
            conversation.add_message(
                role=str(message.get("role") or message.get("author") or message.get("sender") or "user"),
                content=_message_content(message),
                created_at=message.get("created_at") or message.get("timestamp") or message.get("time") or message.get("date"),
                model=message.get("model"),
                metadata={key: value for key, value in message.items() if key not in _MESSAGE_KEYS},
            )
    return conversation


def _conversation_from_messages(path: Path, messages: list[Any]) -> Conversation:
    title = path.stem
    conversation = Conversation(
        id=stable_id(path, title),
        title=title,
        platform="unknown",
        source_path=str(path),
    )
    for message in messages:
        if isinstance(message, dict):
            conversation.messages.append(
                Message(
                    conversation_id=conversation.id,
                    platform=str(message.get("platform") or "unknown"),
                    role=str(message.get("role") or message.get("author") or message.get("sender") or "user"),
                    content=_message_content(message),
                    created_at=message.get("created_at") or message.get("timestamp") or message.get("time") or message.get("date"),
                    model=message.get("model"),
                    title=title,
                    source_path=str(path),
                    metadata={key: value for key, value in message.items() if key not in _MESSAGE_KEYS},
                )
            )
    return conversation


def _message_content(message: dict[str, Any]) -> str:
    for key in ("content", "text", "message", "body", "parts"):
        if key in message:
            return normalize_content(message.get(key))
    return ""


_MESSAGE_KEYS = {
    "role",
    "author",
    "sender",
    "content",
    "text",
    "message",
    "body",
    "parts",
    "created_at",
    "timestamp",
    "time",
    "date",
    "model",
}

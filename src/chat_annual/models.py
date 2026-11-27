from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
import re


ROLE_ALIASES = {
    "human": "user",
    "me": "user",
    "sender": "user",
    "ai": "assistant",
    "bot": "assistant",
    "model": "assistant",
    "llm": "assistant",
    "function": "tool",
}


def normalize_role(role: str | None) -> str:
    if not role:
        return "user"
    normalized = str(role).strip().lower()
    normalized = ROLE_ALIASES.get(normalized, normalized)
    if normalized in {"user", "assistant", "system", "tool"}:
        return normalized
    return "user"


def parse_datetime(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).replace(tzinfo=None) if value.tzinfo else value
    if isinstance(value, str) and re.fullmatch(r'-?\d+(?:\.\d+)?', value.strip()):
        value = float(value.strip())
    if isinstance(value, (int, float)):
        try:
            seconds = float(value) / 1000 if abs(float(value)) >= 100_000_000_000 else float(value)
            return datetime.fromtimestamp(seconds, tz=timezone.utc).replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    for candidate in (text, text.replace(" ", "T", 1)):
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is not None:
                parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
        except ValueError:
            continue
    return None


def datetime_to_iso(value: Any) -> str | None:
    parsed = parse_datetime(value)
    if parsed is None:
        return None
    return parsed.isoformat(timespec="seconds")


def stable_id(*parts: Any) -> str:
    payload = "\n".join("" if part is None else str(part) for part in parts)
    return sha256(payload.encode("utf-8")).hexdigest()[:24]


@dataclass(slots=True)
class Message:
    conversation_id: str
    role: str
    content: str
    platform: str = "unknown"
    id: str | None = None
    created_at: str | None = None
    model: str | None = None
    title: str | None = None
    source_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.role = normalize_role(self.role)
        self.content = normalize_content(self.content)
        self.created_at = datetime_to_iso(self.created_at)
        if not self.id:
            self.id = stable_id(
                self.platform,
                self.conversation_id,
                self.role,
                self.created_at,
                self.content,
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "platform": self.platform,
            "role": self.role,
            "content": self.content,
            "created_at": self.created_at,
            "model": self.model,
            "title": self.title,
            "source_path": self.source_path,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Message":
        return cls(
            id=data.get("id"),
            conversation_id=str(data.get("conversation_id") or "conversation"),
            platform=str(data.get("platform") or "unknown"),
            role=str(data.get("role") or "user"),
            content=normalize_content(data.get("content")),
            created_at=data.get("created_at"),
            model=data.get("model"),
            title=data.get("title"),
            source_path=data.get("source_path"),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass(slots=True)
class Conversation:
    id: str
    title: str = "Untitled conversation"
    platform: str = "unknown"
    messages: list[Message] = field(default_factory=list)
    source_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def add_message(
        self,
        role: str,
        content: Any,
        created_at: Any = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
        id: str | None = None,
    ) -> None:
        text = normalize_content(content)
        if not text:
            return
        self.messages.append(
            Message(
                id=id or stable_id(self.platform, self.id, len(self.messages), role, text),
                conversation_id=self.id,
                platform=self.platform,
                role=role,
                content=text,
                created_at=created_at,
                model=model,
                title=self.title,
                source_path=self.source_path,
                metadata=metadata or {},
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "platform": self.platform,
            "source_path": self.source_path,
            "metadata": self.metadata,
            "messages": [message.to_dict() for message in self.messages],
        }


def normalize_content(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n".join(normalize_content(item) for item in value if normalize_content(item)).strip()
    if isinstance(value, dict):
        if "text" in value:
            return normalize_content(value.get("text"))
        if "content" in value:
            return normalize_content(value.get("content"))
        if "parts" in value:
            return normalize_content(value.get("parts"))
    return str(value).strip()

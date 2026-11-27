from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .models import Conversation, Message


def write_messages_jsonl(conversations: Iterable[Conversation], output_path: str | Path) -> int:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for conversation in conversations:
            for message in conversation.messages:
                handle.write(json.dumps(message.to_dict(), ensure_ascii=False) + "\n")
                count += 1
    return count


def read_messages_jsonl(input_path: str | Path) -> list[Message]:
    path = Path(input_path)
    messages: list[Message] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
                if not isinstance(value, dict) or not isinstance(value.get('content'), str):
                    raise ValueError('Each line must be a message object with string content')
                messages.append(Message.from_dict(value))
            except (ValueError, TypeError) as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
    return messages


def save_messages(messages: Iterable[Message], output_path: str | Path, *, append: bool = False) -> int:
    """Deduplicate namespaced IDs and replace the store atomically after successful import."""
    import os
    import tempfile
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = read_messages_jsonl(path) if append and path.exists() else []
    merged.extend(messages)
    unique = {}
    for msg in merged:
        key = (msg.platform, msg.conversation_id, msg.id, msg.role, msg.created_at, msg.content)
        unique.setdefault(key, msg)
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.messages-', delete=False) as handle:
            temp_name = handle.name
            for msg in unique.values():
                handle.write(json.dumps(msg.to_dict(), ensure_ascii=False) + '\n')
        os.replace(temp_name, path)
    finally:
        if temp_name and Path(temp_name).exists():
            Path(temp_name).unlink()
    return len(unique)

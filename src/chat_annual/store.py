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
                messages.append(Message.from_dict(json.loads(line)))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
    return messages

from __future__ import annotations

import re
from pathlib import Path

from ..models import Conversation, stable_id
from .base import Connector


ROLE_LINE = re.compile(r"^\s*(user|human|me|assistant|ai|bot|system|用户|我|助手|豆包|DeepSeek)\s*[:：]\s*(.*)$", re.IGNORECASE)


class MarkdownConnector(Connector):
    name = "markdown"
    description = "Markdown or text transcripts with role prefixes."
    suffixes = {".md", ".markdown", ".txt"}

    def import_path(self, path: Path) -> list[Conversation]:
        text = path.read_text(encoding="utf-8-sig")
        title = _extract_title(text) or path.stem
        conversation = Conversation(
            id=stable_id("markdown", title, text),
            title=title,
            platform="unknown",
            source_path=str(path),
        )

        current_role: str | None = None
        current_lines: list[str] = []

        def flush() -> None:
            nonlocal current_role, current_lines
            if current_role and current_lines:
                conversation.add_message(current_role, "\n".join(current_lines).strip())
            current_role = None
            current_lines = []

        in_code = False
        for line in text.splitlines():
            match = None if in_code else ROLE_LINE.match(line)
            if match:
                flush()
                role = match.group(1)
                current_role = {'用户': 'user', '我': 'user', '助手': 'assistant', '豆包': 'assistant', 'deepseek': 'assistant'}.get(role.lower(), role)
                current_lines = [match.group(2)] if match.group(2) else []
            elif current_role:
                current_lines.append(line)
            if line.strip().startswith(('```', '~~~')):
                in_code = not in_code

        flush()
        if not conversation.messages and text.strip():
            conversation.add_message("user", text.strip(), metadata={"role_inferred": True})
        return [conversation]


def _extract_title(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip() or None
    return None

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


def summarize_with_llm(analysis: dict[str, Any]) -> str:
    api_key = os.getenv("CHAT_ANNUAL_API_KEY")
    base_url = os.getenv("CHAT_ANNUAL_BASE_URL")
    model = os.getenv("CHAT_ANNUAL_MODEL")
    if not api_key or not base_url or not model:
        raise RuntimeError(
            "LLM summary requires CHAT_ANNUAL_API_KEY, CHAT_ANNUAL_BASE_URL, and CHAT_ANNUAL_MODEL."
        )

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You write thoughtful annual-review summaries from aggregate AI chat analytics. "
                    "Do not claim access to raw chats. Be specific, warm, and privacy-aware."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Create a concise annual-review narrative from these aggregate stats. "
                    "Include patterns, likely themes, and 3 reflective suggestions.\n\n"
                    f"{json.dumps(_compact_analysis(analysis), ensure_ascii=False, indent=2)}"
                ),
            },
        ],
        "temperature": 0.7,
    }
    request = urllib.request.Request(
        url=f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"LLM request failed: {exc}") from exc

    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Unexpected LLM response shape: {data}") from exc


def _compact_analysis(analysis: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "year",
        "total_messages",
        "total_conversations",
        "user_messages",
        "assistant_messages",
        "active_days",
        "estimated_tokens",
        "user_questions",
        "code_blocks",
        "first_message_at",
        "last_message_at",
        "average_messages_per_conversation",
        "platforms",
        "models",
        "months",
        "hours",
        "top_terms",
        "top_conversations",
    ]
    return {key: analysis.get(key) for key in keys}

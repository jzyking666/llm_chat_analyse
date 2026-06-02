from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from .models import Message, parse_datetime


WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+-]{2,}")
CJK_RE = re.compile(r"[\u4e00-\u9fff]{2,}")
URL_RE = re.compile(r"https?://\S+")

STOPWORDS = {
    "about",
    "after",
    "again",
    "also",
    "and",
    "are",
    "because",
    "but",
    "can",
    "could",
    "for",
    "from",
    "have",
    "help",
    "how",
    "into",
    "let",
    "make",
    "more",
    "need",
    "not",
    "one",
    "please",
    "project",
    "should",
    "that",
    "the",
    "this",
    "use",
    "want",
    "what",
    "when",
    "with",
    "would",
    "you",
    "your",
}


@dataclass(slots=True)
class AnalysisOptions:
    year: int | None = None


def analyze_messages(messages: Iterable[Message], options: AnalysisOptions | None = None) -> dict[str, Any]:
    options = options or AnalysisOptions()
    selected = [message for message in messages if _in_year(message, options.year)]

    conversations: dict[str, list[Message]] = defaultdict(list)
    platforms: Counter[str] = Counter()
    models: Counter[str] = Counter()
    roles: Counter[str] = Counter()
    months: Counter[str] = Counter()
    weekdays: Counter[str] = Counter()
    hours: Counter[str] = Counter()
    active_days: set[str] = set()
    terms: Counter[str] = Counter()
    titles: Counter[str] = Counter()

    characters = 0
    user_questions = 0
    code_blocks = 0
    links = 0
    dated_messages: list[datetime] = []

    for message in selected:
        conversations[message.conversation_id].append(message)
        platforms[message.platform or "unknown"] += 1
        roles[message.role or "unknown"] += 1
        if message.model:
            models[message.model] += 1
        if message.title:
            titles[message.title] += 1

        characters += len(message.content)
        code_blocks += message.content.count("```")
        links += len(URL_RE.findall(message.content))
        if message.role == "user" and ("?" in message.content or "？" in message.content):
            user_questions += 1
        terms.update(_extract_terms(message.content))

        created_at = parse_datetime(message.created_at)
        if created_at:
            dated_messages.append(created_at)
            months[created_at.strftime("%Y-%m")] += 1
            weekdays[created_at.strftime("%A")] += 1
            hours[f"{created_at.hour:02d}:00"] += 1
            active_days.add(created_at.date().isoformat())

    conversation_sizes = [len(items) for items in conversations.values()]
    user_messages = roles.get("user", 0)
    assistant_messages = roles.get("assistant", 0)
    total_messages = len(selected)

    return {
        "year": options.year,
        "total_messages": total_messages,
        "total_conversations": len(conversations),
        "user_messages": user_messages,
        "assistant_messages": assistant_messages,
        "system_messages": roles.get("system", 0),
        "tool_messages": roles.get("tool", 0),
        "characters": characters,
        "estimated_tokens": math.ceil(characters / 4) if characters else 0,
        "user_questions": user_questions,
        "code_blocks": code_blocks // 2,
        "links": links,
        "active_days": len(active_days),
        "first_message_at": min(dated_messages).isoformat(timespec="seconds") if dated_messages else None,
        "last_message_at": max(dated_messages).isoformat(timespec="seconds") if dated_messages else None,
        "average_messages_per_conversation": round(total_messages / len(conversations), 2) if conversations else 0,
        "average_user_message_chars": _average_length(selected, "user"),
        "average_assistant_message_chars": _average_length(selected, "assistant"),
        "platforms": platforms.most_common(),
        "models": models.most_common(10),
        "roles": roles.most_common(),
        "months": months.most_common(),
        "weekdays": weekdays.most_common(),
        "hours": hours.most_common(),
        "top_terms": terms.most_common(30),
        "top_conversations": titles.most_common(10),
    }


def _in_year(message: Message, year: int | None) -> bool:
    if year is None:
        return True
    created_at = parse_datetime(message.created_at)
    return created_at is not None and created_at.year == year


def _average_length(messages: list[Message], role: str) -> float:
    selected = [len(message.content) for message in messages if message.role == role]
    if not selected:
        return 0
    return round(sum(selected) / len(selected), 2)


def _extract_terms(text: str) -> Counter[str]:
    counter: Counter[str] = Counter()
    for match in WORD_RE.findall(text.lower()):
        if match not in STOPWORDS and not match.isdigit():
            counter[match] += 1
    for sequence in CJK_RE.findall(text):
        for gram in _cjk_grams(sequence):
            counter[gram] += 1
    return counter


def _cjk_grams(sequence: str) -> list[str]:
    if len(sequence) <= 4:
        return [sequence]
    return [sequence[index : index + 2] for index in range(0, len(sequence) - 1)]

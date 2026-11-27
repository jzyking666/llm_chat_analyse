from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from .models import Message, parse_datetime
from .local_insights import enrich_analysis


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

WEEKDAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass(slots=True)
class AnalysisOptions:
    year: int | None = None


def analyze_messages(messages: Iterable[Message], options: AnalysisOptions | None = None) -> dict[str, Any]:
    options = options or AnalysisOptions()
    selected = [message for message in messages if _in_year(message, options.year)]

    conversations: dict[tuple[str, str], list[Message]] = defaultdict(list)
    platforms: Counter[str] = Counter()
    models: Counter[str] = Counter()
    roles: Counter[str] = Counter()
    months: Counter[str] = Counter()
    weekdays: Counter[str] = Counter()
    hours: Counter[str] = Counter()
    days: Counter[str] = Counter()
    active_days: set[str] = set()
    terms: Counter[str] = Counter()
    user_terms: Counter[str] = Counter()
    assistant_terms: Counter[str] = Counter()
    titles: Counter[str] = Counter()
    conversation_meta: dict[tuple[str, str], dict[str, str]] = {}

    characters = 0
    user_questions = 0
    code_blocks = 0
    links = 0
    dated_messages: list[datetime] = []

    for message in selected:
        conversation_key = (message.platform, message.conversation_id)
        conversations[conversation_key].append(message)
        platforms[message.platform or "unknown"] += 1
        roles[message.role or "unknown"] += 1
        if message.model:
            models[message.model] += 1
        if message.title:
            titles[message.title] += 1
        conversation_meta.setdefault(
            conversation_key,
            {
                "title": message.title or "Untitled conversation",
                "platform": message.platform or "unknown",
            },
        )

        characters += len(message.content)
        code_blocks += message.content.count("```")
        links += len(URL_RE.findall(message.content))
        if message.role == "user" and ("?" in message.content or "？" in message.content):
            user_questions += 1
        extracted_terms = _extract_terms(message.content)
        terms.update(extracted_terms)
        if message.role == "user":
            user_terms.update(extracted_terms)
        elif message.role == "assistant":
            assistant_terms.update(extracted_terms)

        created_at = parse_datetime(message.created_at)
        if created_at:
            dated_messages.append(created_at)
            months[created_at.strftime("%Y-%m")] += 1
            weekdays[created_at.strftime("%A")] += 1
            hours[f"{created_at.hour:02d}:00"] += 1
            day = created_at.date().isoformat()
            days[day] += 1
            active_days.add(day)

    conversation_sizes = [len(items) for items in conversations.values()]
    user_messages = roles.get("user", 0)
    assistant_messages = roles.get("assistant", 0)
    total_messages = len(selected)
    longest_conversation_id = _max_key(conversations, key=lambda conv_id: len(conversations[conv_id]))
    longest_conversation = _conversation_summary(longest_conversation_id, conversations, conversation_meta)

    return enrich_analysis({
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
        "question_rate": round(user_questions / user_messages, 2) if user_messages else 0,
        "code_blocks": code_blocks // 2,
        "links": links,
        "active_days": len(active_days),
        "messages_per_active_day": round(total_messages / len(active_days), 2) if active_days else 0,
        "first_message_at": min(dated_messages).isoformat(timespec="seconds") if dated_messages else None,
        "last_message_at": max(dated_messages).isoformat(timespec="seconds") if dated_messages else None,
        "average_messages_per_conversation": round(total_messages / len(conversations), 2) if conversations else 0,
        "average_user_message_chars": _average_length(selected, "user"),
        "average_assistant_message_chars": _average_length(selected, "assistant"),
        "median_conversation_messages": _median(conversation_sizes),
        "assistant_to_user_ratio": round(assistant_messages / user_messages, 2) if user_messages else 0,
        "platforms": platforms.most_common(),
        "models": models.most_common(10),
        "roles": roles.most_common(),
        "months": months.most_common(),
        "month_series": sorted(months.items()),
        "weekdays": weekdays.most_common(),
        "weekday_series": [(day, weekdays.get(day, 0)) for day in WEEKDAY_ORDER],
        "hours": hours.most_common(),
        "hour_series": [(f"{hour:02d}:00", hours.get(f"{hour:02d}:00", 0)) for hour in range(24)],
        "top_terms": terms.most_common(30),
        "top_user_terms": user_terms.most_common(20),
        "top_assistant_terms": assistant_terms.most_common(20),
        "top_conversations": titles.most_common(10),
        "busiest_day": _counter_top_dict(days, "date", "messages"),
        "longest_conversation": longest_conversation,
    }, selected)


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


def _median(values: list[int]) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[midpoint])
    return round((ordered[midpoint - 1] + ordered[midpoint]) / 2, 2)


def _max_key(mapping: dict[tuple[str, str], Any], key: Any) -> tuple[str, str] | None:
    if not mapping:
        return None
    return max(mapping, key=key)


def _conversation_summary(
    conversation_id: tuple[str, str] | None,
    conversations: dict[tuple[str, str], list[Message]],
    conversation_meta: dict[tuple[str, str], dict[str, str]],
) -> dict[str, Any] | None:
    if not conversation_id:
        return None
    meta = conversation_meta.get(conversation_id, {})
    return {
        "id": conversation_id[1],
        "title": meta.get("title") or "Untitled conversation",
        "platform": meta.get("platform") or "unknown",
        "messages": len(conversations[conversation_id]),
    }


def _counter_top_dict(counter: Counter[str], key_name: str, value_name: str) -> dict[str, Any] | None:
    if not counter:
        return None
    key, value = counter.most_common(1)[0]
    return {key_name: key, value_name: value}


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

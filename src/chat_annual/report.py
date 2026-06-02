from __future__ import annotations

from typing import Any


def render_markdown_report(analysis: dict[str, Any], llm_summary: str | None = None) -> str:
    year = analysis.get("year") or "All Years"
    lines = [
        f"# Chat Annual Report: {year}",
        "",
        "A local-first summary of your conversations with AI assistants.",
        "",
    ]

    if llm_summary:
        lines.extend(["## Narrative Summary", "", llm_summary.strip(), ""])

    lines.extend(
        [
            "## At a Glance",
            "",
            f"- Conversations: {analysis['total_conversations']}",
            f"- Messages: {analysis['total_messages']}",
            f"- User messages: {analysis['user_messages']}",
            f"- Assistant messages: {analysis['assistant_messages']}",
            f"- Active days: {analysis['active_days']}",
            f"- Estimated tokens: {analysis['estimated_tokens']}",
            f"- Questions asked: {analysis['user_questions']}",
            f"- Code blocks discussed: {analysis['code_blocks']}",
            "",
        ]
    )

    if analysis.get("first_message_at") or analysis.get("last_message_at"):
        lines.extend(
            [
                "## Timeline",
                "",
                f"- First message: {analysis.get('first_message_at') or 'unknown'}",
                f"- Last message: {analysis.get('last_message_at') or 'unknown'}",
                f"- Average messages per conversation: {analysis['average_messages_per_conversation']}",
                f"- Average user message length: {analysis['average_user_message_chars']} chars",
                f"- Average assistant message length: {analysis['average_assistant_message_chars']} chars",
                "",
            ]
        )

    _append_ranked(lines, "Most Active Months", analysis.get("months", []), "messages")
    _append_ranked(lines, "Favorite Hours", analysis.get("hours", []), "messages")
    _append_ranked(lines, "Platforms", analysis.get("platforms", []), "messages")
    _append_ranked(lines, "Models", analysis.get("models", []), "messages")
    _append_ranked(lines, "Recurring Terms", analysis.get("top_terms", []), "mentions")
    _append_ranked(lines, "Largest Conversations", analysis.get("top_conversations", []), "messages")

    lines.extend(
        [
            "## Reflection Prompts",
            "",
            "- What did you repeatedly ask AI to help you understand?",
            "- Which projects moved from vague idea to concrete artifact?",
            "- Which conversations would you want to revisit next year?",
            "- What should your AI tools forget, protect, or handle more carefully?",
            "",
            "## Privacy Note",
            "",
            "This report was generated from local normalized chat data. If LLM summarization was enabled, V0 sends aggregate analytics rather than raw full conversations.",
            "",
        ]
    )

    return "\n".join(lines)


def _append_ranked(lines: list[str], title: str, rows: list[tuple[str, int]], unit: str) -> None:
    if not rows:
        return
    lines.extend([f"## {title}", ""])
    for name, count in rows[:10]:
        lines.append(f"- {name}: {count} {unit}")
    lines.append("")

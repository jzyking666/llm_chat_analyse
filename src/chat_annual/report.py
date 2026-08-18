from __future__ import annotations

from typing import Any


def render_markdown_report(analysis: dict[str, Any], llm_summary: str | None = None, llm_insights: dict[str, Any] | None = None) -> str:
    year = analysis.get("year") or "All Years"
    insights = llm_insights or {}
    narrative = llm_summary or insights.get("narrative_summary")
    lines = [
        f"# Chat Annual Report: {year}",
        "",
        "A local-first summary of your conversations with AI assistants.",
        "",
    ]

    if insights.get("year_title") or insights.get("tagline"):
        lines.extend(
            [
                "## Wrapped Summary",
                "",
                f"- Title: {insights.get('year_title') or f'Your AI Year in {year}'}",
                f"- Tagline: {insights.get('tagline') or 'A private recap of your AI conversations.'}",
                f"- Vibe: {insights.get('vibe') or 'Curious builder energy'}",
                "",
            ]
        )

    if narrative:
        lines.extend(["## Narrative Summary", "", str(narrative).strip(), ""])

    persona = insights.get("persona") if isinstance(insights.get("persona"), dict) else None
    if persona:
        lines.extend(
            [
                "## AI Persona",
                "",
                f"**{persona.get('name', 'The Curious Builder')}**",
                "",
                str(persona.get("description", "You used AI as a thinking partner.")).strip(),
                "",
            ]
        )

    _append_themes(lines, insights.get("themes") if isinstance(insights.get("themes"), list) else [])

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

    busiest = analysis.get("busiest_day") or {}
    longest = analysis.get("longest_conversation") or {}
    if busiest or longest:
        lines.extend(["## High Scores", ""])
        if busiest:
            lines.append(f"- Busiest day: {busiest.get('date')} ({busiest.get('messages')} messages)")
        if longest:
            lines.append(f"- Longest conversation: {longest.get('title')} ({longest.get('messages')} messages)")
        lines.append("")

    _append_ranked(lines, "Most Active Months", analysis.get("months", []), "messages")
    _append_ranked(lines, "Favorite Hours", analysis.get("hours", []), "messages")
    _append_ranked(lines, "Platforms", analysis.get("platforms", []), "messages")
    _append_ranked(lines, "Models", analysis.get("models", []), "messages")
    _append_ranked(lines, "Recurring Terms", analysis.get("top_terms", []), "mentions")
    _append_ranked(lines, "Largest Conversations", analysis.get("top_conversations", []), "messages")

    _append_string_section(lines, "Achievements", insights.get("achievements"))
    _append_string_section(lines, "Surprising Patterns", insights.get("surprising_patterns"))
    _append_string_section(lines, "Recommendations", insights.get("recommendations"))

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
            str(insights.get("privacy_note") or "This report was generated from local normalized chat data. Content-aware LLM analysis is opt-in."),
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


def _append_themes(lines: list[str], themes: list[Any]) -> None:
    if not themes:
        return
    lines.extend(["## Themes", ""])
    for theme in themes[:6]:
        if isinstance(theme, dict):
            lines.append(f"### {theme.get('name', 'Theme')}")
            lines.append("")
            lines.append(str(theme.get("summary") or "A recurring pattern in your AI conversations."))
            lines.append("")
            lines.append(f"Why it matters: {theme.get('why_it_matters') or 'It shows where AI gave you repeated leverage.'}")
            lines.append("")
        else:
            lines.append(f"- {theme}")
    lines.append("")


def _append_string_section(lines: list[str], title: str, items: Any) -> None:
    if not isinstance(items, list) or not items:
        return
    lines.extend([f"## {title}", ""])
    for item in items[:8]:
        lines.append(f"- {item}")
    lines.append("")

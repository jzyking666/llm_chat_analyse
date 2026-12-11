from __future__ import annotations

from typing import Any
from .report_details import detail_sections


def render_markdown_report(analysis: dict[str, Any], llm_summary: str | None = None, llm_insights: dict[str, Any] | None = None) -> str:
    year = analysis.get("year") or "全部年份"
    insights = llm_insights or {}
    narrative = llm_summary or insights.get("narrative_summary")
    lines = [
        f"# Chat Annual 对话回顾： {year}",
        "",
        "基于本地档案生成的 AI 对话回顾。",
        "",
    ]

    if insights.get("year_title") or insights.get("tagline"):
        lines.extend(
            [
                "## 回顾概览",
                "",
                f"- Title: {insights.get('year_title') or f'Your AI Year in {year}'}",
                f"- Tagline: {insights.get('tagline') or 'A private recap of your AI conversations.'}",
                f"- Vibe: {insights.get('vibe') or 'Curious builder energy'}",
                "",
            ]
        )

    if narrative:
        lines.extend(["## 对话里的故事", "", str(narrative).strip(), ""])

    persona = insights.get("persona") if isinstance(insights.get("persona"), dict) else None
    if persona:
        lines.extend(
            [
                "## 使用足迹",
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
            "## 使用概览",
            "",
            f"- 会话数量： {analysis['total_conversations']}",
            f"- 消息总量： {analysis['total_messages']}",
            f"- 用户消息： {analysis['user_messages']}",
            f"- 助手消息： {analysis['assistant_messages']}",
            f"- 活跃天数： {analysis['active_days']}",
            f"- 聊天档案粗估 token（与本次模型调用分别统计）： {analysis['estimated_tokens']}",
            f"- 含问号的用户消息： {analysis['user_questions']}",
            f"- 代码块： {analysis['code_blocks']}",
            "",
        ]
    )

    if analysis.get("first_message_at") or analysis.get("last_message_at"):
        lines.extend(
            [
                "## 时间范围",
                "",
                f"- 最早记录： {analysis.get('first_message_at') or 'unknown'}",
                f"- 最晚记录： {analysis.get('last_message_at') or 'unknown'}",
                f"- 平均每会话消息数： {analysis['average_messages_per_conversation']}",
                f"- 用户消息平均长度： {analysis['average_user_message_chars']} chars",
                f"- 助手消息平均长度： {analysis['average_assistant_message_chars']} chars",
                "",
            ]
        )

    busiest = analysis.get("busiest_day") or {}
    longest = analysis.get("longest_conversation") or {}
    if busiest or longest:
        lines.extend(["## 记录之最", ""])
        if busiest:
            lines.append(f"- 最活跃日期： {busiest.get('date')} ({busiest.get('messages')} messages)")
        if longest:
            lines.append(f"- 最长会话： {longest.get('title')} ({longest.get('messages')} messages)")
        lines.append("")

    _append_ranked(lines, "活跃月份", analysis.get("months", []), "messages")
    _append_ranked(lines, "常用时段（UTC）", analysis.get("hours", []), "messages")
    _append_ranked(lines, "平台", analysis.get("platforms", []), "messages")
    _append_ranked(lines, "模型", analysis.get("models", []), "messages")
    _append_ranked(lines, "高频词", analysis.get("top_terms", []), "mentions")
    _append_ranked(lines, "消息最多的会话", analysis.get("top_conversations", []), "messages")

    _append_string_section(lines, "积累与进展", insights.get("achievements"))
    _append_string_section(lines, "值得留意的规律", insights.get("surprising_patterns"))
    _append_string_section(lines, "下一步建议", insights.get("recommendations"))

    lines.extend(
        [
            "## 回顾问题",
            "",
            "- 哪些问题你反复向 AI 提问？",
            "- 哪些项目已经有实际产出，哪些还停留在讨论阶段？",
            "- 哪些会话值得稍后重新回访？",
            "- 哪些内容需要在分享前进一步保护？",
            "",
            "## 隐私说明",
            "",
            str(insights.get("privacy_note") or "This report was generated from local normalized chat data. Content-aware LLM analysis is opt-in."),
            "",
        ]
    )

    for title, items in detail_sections(analysis, insights):
        lines.extend([f"## {title}", "", *[f"- {line}" for line in items if line], ""])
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
    lines.extend(["## 主题", ""])
    for theme in themes[:6]:
        if isinstance(theme, dict):
            lines.append(f"### {theme.get('name', 'Theme')}")
            lines.append("")
            lines.append(str(theme.get("summary") or "A recurring pattern in your AI conversations."))
            lines.append("")
            lines.append(f"启发： {theme.get('why_it_matters') or 'It shows where AI gave you repeated leverage.'}")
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

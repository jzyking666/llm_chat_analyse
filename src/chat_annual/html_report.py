from __future__ import annotations

import html
import json
import math
from typing import Any


THEME_COLORS = ["#ff8a00", "#00d2ff", "#fc5c7d", "#9cff6e", "#f9f871", "#b388ff"]


def render_html_report(analysis: dict[str, Any], llm_insights: dict[str, Any] | None = None) -> str:
    insights = _fallback_insights(analysis)
    if llm_insights:
        insights = _deep_merge(insights, llm_insights)

    year = analysis.get("year") or "All Years"
    title = insights.get("year_title") or f"Chat Annual: {year}"
    tagline = insights.get("tagline") or "A local-first recap of your AI conversations."
    persona = insights.get("persona") or {}
    share_card = insights.get("share_card") or {}

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_e(title)}</title>
  <style>{_css()}</style>
</head>
<body>
  <main class="page-shell">
    <section class="hero section-card reveal">
      <div class="orb orb-one"></div>
      <div class="orb orb-two"></div>
      <p class="eyebrow">Chat Annual / { _e(str(year)) }</p>
      <h1>{_e(title)}</h1>
      <p class="tagline">{_e(tagline)}</p>
      <div class="hero-grid">
        {_stat_tile("Messages", analysis.get("total_messages", 0), "total exchanges normalized")}
        {_stat_tile("Conversations", analysis.get("total_conversations", 0), "threads in the archive")}
        {_stat_tile("Active Days", analysis.get("active_days", 0), "days with AI momentum")}
        {_stat_tile("Questions", analysis.get("user_questions", 0), "curiosity receipts")}
      </div>
    </section>

    <section class="section-card persona-card reveal">
      <div>
        <p class="eyebrow">Your AI Persona</p>
        <h2>{_e(persona.get("name", "The Curious Builder"))}</h2>
        <p>{_e(persona.get("description", "You returned to AI as a thinking partner for questions, projects, and decisions."))}</p>
      </div>
      <div class="vibe-meter">
        <span>Vibe</span>
        <strong>{_e(insights.get("vibe", "Curious builder energy"))}</strong>
      </div>
    </section>

    <section class="section-card narrative reveal">
      <p class="eyebrow">The Story</p>
      <h2>Your year, compressed</h2>
      <p>{_e(insights.get("narrative_summary", "Your archive shows a pattern of recurring questions, practical experiments, and AI-assisted reflection."))}</p>
    </section>

    <section class="split-grid reveal">
      <article class="section-card chart-card">
        <p class="eyebrow">Rhythm</p>
        <h2>When the chats happened</h2>
        {_bar_chart(analysis.get("month_series") or analysis.get("months") or [], "Monthly messages")}
      </article>
      <article class="section-card chart-card">
        <p class="eyebrow">Clock Signal</p>
        <h2>Your favorite hours</h2>
        {_spark_bars(analysis.get("hour_series") or [], "Hour of day")}
      </article>
    </section>

    <section class="section-card reveal">
      <p class="eyebrow">Themes</p>
      <h2>The loops you kept returning to</h2>
      <div class="theme-grid">
        {_theme_cards(insights.get("themes") or [])}
      </div>
    </section>

    <section class="split-grid reveal">
      <article class="section-card chart-card">
        <p class="eyebrow">Tools</p>
        <h2>Platforms and models</h2>
        {_donut_chart(analysis.get("platforms") or [], "Platform mix")}
        {_ranked_list("Top models", analysis.get("models") or [], "messages")}
      </article>
      <article class="section-card chart-card">
        <p class="eyebrow">Vocabulary</p>
        <h2>Recurring terms</h2>
        {_word_cloud(analysis.get("top_terms") or [])}
      </article>
    </section>

    <section class="split-grid reveal">
      <article class="section-card">
        <p class="eyebrow">High Scores</p>
        <h2>Small trophies</h2>
        <div class="trophy-list">
          {_trophy("Busiest day", _busiest_day_text(analysis), "The day your archive spiked.")}
          {_trophy("Longest thread", _longest_conversation_text(analysis), "The conversation that became a proper rabbit hole.")}
          {_trophy("Average session", str(analysis.get("average_messages_per_conversation", 0)), "messages per conversation")}
          {_trophy("Assistant ratio", str(analysis.get("assistant_to_user_ratio", 0)), "assistant messages per user message")}
        </div>
      </article>
      <article class="section-card">
        <p class="eyebrow">Surprises</p>
        <h2>Patterns worth noticing</h2>
        {_bullet_list(insights.get("surprising_patterns") or [])}
      </article>
    </section>

    <section class="section-card reveal">
      <p class="eyebrow">Achievements</p>
      <h2>What your chats suggest you did</h2>
      {_numbered_cards(insights.get("achievements") or [])}
    </section>

    <section class="section-card reveal">
      <p class="eyebrow">Next Year</p>
      <h2>Recommendations from the archive</h2>
      {_numbered_cards(insights.get("recommendations") or [])}
    </section>

    <section class="share-wrap reveal">
      <article class="share-card">
        <p>My Chat Annual</p>
        <h2>{_e(share_card.get("headline", "My AI year had receipts"))}</h2>
        <strong>{_e(str(share_card.get("stat_value", analysis.get("total_messages", 0))))}</strong>
        <span>{_e(share_card.get("stat_label", "messages"))}</span>
        <small>{_e(share_card.get("subhead", "Questions, projects, patterns, and a little chaos."))}</small>
      </article>
    </section>

    <section class="privacy-note reveal">
      <p><strong>Privacy note:</strong> {_e(insights.get("privacy_note", "Generated locally. LLM analysis only uses message samples when explicitly enabled."))}</p>
      <p>Generated by Chat Annual. Open source, local-first, and allergic to mysterious data pipelines.</p>
    </section>
  </main>
  <script>{_script()}</script>
</body>
</html>
"""


def _fallback_insights(analysis: dict[str, Any]) -> dict[str, Any]:
    year = analysis.get("year") or "All Years"
    terms = ", ".join(str(item[0]) for item in (analysis.get("top_terms") or [])[:5]) or "your recurring questions"
    return {
        "year_title": f"Your AI Year in {year}",
        "tagline": "A Wrapped-style recap of the questions, projects, and patterns you brought to AI.",
        "narrative_summary": (
            f"Across {analysis.get('total_conversations', 0)} conversations and {analysis.get('total_messages', 0)} messages, "
            f"your archive points toward recurring focus areas like {terms}."
        ),
        "persona": {
            "name": "The Curious Builder",
            "description": "You used AI as a thinking partner: part searchlight, part rubber duck, part project co-pilot.",
        },
        "vibe": "Curious builder energy",
        "themes": [
            {"name": "Recurring Focus", "summary": f"Top terms include {terms}.", "why_it_matters": "Repeated topics often reveal where AI gave you leverage or relief."},
            {"name": "Working Rhythm", "summary": "Your timestamps show when AI fit into your day.", "why_it_matters": "Rhythm turns a pile of chats into a behavioral pattern."},
            {"name": "Tool Mix", "summary": "Platform and model usage show which assistants earned your trust.", "why_it_matters": "The tools you return to are part of your creative environment."},
        ],
        "achievements": [
            f"Built an archive with {analysis.get('total_messages', 0)} normalized messages.",
            f"Asked {analysis.get('user_questions', 0)} explicit questions.",
            f"Stayed active across {analysis.get('active_days', 0)} days.",
        ],
        "surprising_patterns": [
            "Your repeated terms are a compact map of what kept pulling your attention back.",
            "Your busiest hours show when AI became easiest to reach for.",
            "The longest conversations are likely where vague curiosity became real work.",
        ],
        "recommendations": [
            "Revisit the longest conversations and extract unfinished next actions.",
            "Turn your top recurring terms into a learning or project backlog.",
            "Create a private archive habit before your chat history gets too large to reason about.",
        ],
        "share_card": {
            "headline": "My AI year had receipts",
            "subhead": "Questions, projects, patterns, and a little chaos.",
            "stat_label": "messages",
            "stat_value": str(analysis.get("total_messages", 0)),
        },
        "privacy_note": "Generated locally from normalized chat data. Content-aware LLM analysis is opt-in.",
    }


def _css() -> str:
    return """
@import url('https://fonts.googleapis.com/css2?family=Archivo+Black&family=Space+Grotesk:wght@400;500;700&display=swap');
:root {
  --ink: #fffaf0;
  --muted: rgba(255, 250, 240, 0.72);
  --panel: rgba(18, 20, 30, 0.72);
  --panel-strong: rgba(9, 10, 16, 0.9);
  --line: rgba(255, 255, 255, 0.16);
  --hot: #ff8a00;
  --cyan: #00d2ff;
  --pink: #fc5c7d;
  --green: #9cff6e;
  --paper: #fff7df;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  color: var(--ink);
  font-family: 'Space Grotesk', 'Trebuchet MS', sans-serif;
  background:
    radial-gradient(circle at 10% 10%, rgba(255, 138, 0, 0.38), transparent 28rem),
    radial-gradient(circle at 88% 0%, rgba(0, 210, 255, 0.30), transparent 26rem),
    radial-gradient(circle at 70% 70%, rgba(252, 92, 125, 0.26), transparent 28rem),
    linear-gradient(145deg, #08080c 0%, #15131e 48%, #25200f 100%);
  min-height: 100vh;
}
body::before {
  content: '';
  position: fixed;
  inset: 0;
  pointer-events: none;
  background-image: linear-gradient(rgba(255,255,255,0.04) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.04) 1px, transparent 1px);
  background-size: 42px 42px;
  mask-image: linear-gradient(to bottom, rgba(0,0,0,0.9), transparent 85%);
}
.page-shell { width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 32px 0 64px; }
.section-card {
  position: relative;
  overflow: hidden;
  border: 1px solid var(--line);
  background: linear-gradient(145deg, rgba(255,255,255,0.13), rgba(255,255,255,0.04));
  box-shadow: 0 24px 80px rgba(0, 0, 0, 0.34);
  backdrop-filter: blur(20px);
  border-radius: 34px;
  padding: clamp(24px, 4vw, 52px);
  margin: 22px 0;
}
.hero { min-height: 680px; display: flex; flex-direction: column; justify-content: space-between; background: linear-gradient(135deg, rgba(255, 138, 0, 0.34), rgba(0, 210, 255, 0.10) 45%, rgba(252, 92, 125, 0.28)); }
.eyebrow { color: var(--green); font-size: 0.82rem; text-transform: uppercase; letter-spacing: 0.18em; font-weight: 700; margin: 0 0 16px; }
h1, h2 { font-family: 'Archivo Black', Impact, sans-serif; line-height: 0.94; letter-spacing: -0.05em; margin: 0; text-wrap: balance; }
h1 { font-size: clamp(4rem, 12vw, 10.5rem); max-width: 970px; text-transform: uppercase; }
h2 { font-size: clamp(2.2rem, 5vw, 5.6rem); }
p { color: var(--muted); line-height: 1.65; font-size: 1.05rem; }
.tagline { color: var(--ink); font-size: clamp(1.3rem, 2.4vw, 2.25rem); max-width: 800px; }
.hero-grid, .split-grid, .theme-grid { display: grid; gap: 18px; }
.hero-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); margin-top: 32px; }
.split-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.theme-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); margin-top: 22px; }
.stat-tile, .theme-card, .trophy, .number-card {
  border: 1px solid var(--line);
  border-radius: 26px;
  padding: 22px;
  background: rgba(0,0,0,0.24);
}
.stat-tile strong { display: block; font-family: 'Archivo Black', Impact, sans-serif; font-size: clamp(2.4rem, 5vw, 5.2rem); line-height: 0.9; }
.stat-tile span, .trophy span, .share-card span { color: var(--muted); }
.persona-card { display: grid; grid-template-columns: 1fr minmax(220px, 320px); align-items: center; gap: 24px; }
.vibe-meter { min-height: 240px; border-radius: 999px; display: grid; place-content: center; text-align: center; background: conic-gradient(from 210deg, var(--hot), var(--pink), var(--cyan), var(--green), var(--hot)); color: #101014; padding: 28px; }
.vibe-meter span { text-transform: uppercase; letter-spacing: 0.16em; font-size: 0.78rem; font-weight: 700; }
.vibe-meter strong { font-size: 1.7rem; line-height: 1.05; }
.narrative p { font-size: clamp(1.25rem, 2vw, 1.75rem); color: var(--ink); max-width: 900px; }
.chart-card svg { width: 100%; height: auto; margin-top: 18px; }
.rank-list { display: grid; gap: 10px; margin-top: 22px; }
.rank-row { display: grid; grid-template-columns: 1fr auto; gap: 16px; padding: 12px 0; border-bottom: 1px solid var(--line); }
.word-cloud { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
.word-cloud span { border: 1px solid var(--line); border-radius: 999px; padding: 10px 14px; background: rgba(255,255,255,0.08); }
.theme-card:nth-child(3n+1) { background: linear-gradient(145deg, rgba(255,138,0,0.24), rgba(0,0,0,0.22)); }
.theme-card:nth-child(3n+2) { background: linear-gradient(145deg, rgba(0,210,255,0.22), rgba(0,0,0,0.22)); }
.theme-card:nth-child(3n+3) { background: linear-gradient(145deg, rgba(252,92,125,0.22), rgba(0,0,0,0.22)); }
.theme-card h3 { margin: 0 0 12px; font-size: 1.5rem; }
.trophy-list, .number-grid { display: grid; gap: 14px; margin-top: 20px; }
.trophy strong { display: block; font-size: 1.45rem; margin: 8px 0; }
.number-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.number-card { display: grid; grid-template-columns: auto 1fr; gap: 16px; align-items: start; }
.number-card b { width: 42px; height: 42px; border-radius: 999px; display: grid; place-items: center; background: var(--paper); color: #121212; }
.bullet-list { margin: 22px 0 0; padding: 0; list-style: none; display: grid; gap: 14px; }
.bullet-list li { padding: 16px 18px; border-left: 4px solid var(--green); background: rgba(255,255,255,0.07); border-radius: 18px; color: var(--ink); }
.share-wrap { display: grid; place-items: center; margin: 28px 0; }
.share-card { width: min(440px, 100%); aspect-ratio: 4 / 5; border-radius: 38px; padding: 34px; display: flex; flex-direction: column; justify-content: space-between; background: radial-gradient(circle at 20% 15%, #fff2a6, transparent 28%), linear-gradient(145deg, #ff8a00, #fc5c7d 50%, #00d2ff); color: #111; box-shadow: 0 32px 90px rgba(0,0,0,0.36); }
.share-card p, .share-card small { color: rgba(0,0,0,0.72); font-weight: 700; }
.share-card h2 { font-size: clamp(2.4rem, 9vw, 4.6rem); }
.share-card strong { font-family: 'Archivo Black', Impact, sans-serif; font-size: clamp(4rem, 16vw, 7rem); line-height: 0.85; }
.share-card span { color: rgba(0,0,0,0.72); font-weight: 700; text-transform: uppercase; letter-spacing: 0.12em; }
.privacy-note { color: var(--muted); padding: 12px 6px; }
.orb { position: absolute; border-radius: 999px; filter: blur(2px); opacity: 0.7; }
.orb-one { width: 180px; height: 180px; right: 8%; top: 12%; background: var(--green); mix-blend-mode: screen; animation: float 8s ease-in-out infinite; }
.orb-two { width: 120px; height: 120px; right: 24%; bottom: 16%; background: var(--cyan); mix-blend-mode: screen; animation: float 10s ease-in-out infinite reverse; }
.reveal { opacity: 0; transform: translateY(24px); transition: 700ms ease; }
.reveal.visible { opacity: 1; transform: translateY(0); }
@keyframes float { 0%, 100% { transform: translateY(0) rotate(0deg); } 50% { transform: translateY(-28px) rotate(12deg); } }
@media (max-width: 880px) {
  .hero { min-height: auto; }
  .hero-grid, .split-grid, .theme-grid, .persona-card, .number-grid { grid-template-columns: 1fr; }
  .section-card { border-radius: 26px; }
}
"""


def _script() -> str:
    return """
const observer = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) entry.target.classList.add('visible');
  });
}, { threshold: 0.14 });
document.querySelectorAll('.reveal').forEach((node) => observer.observe(node));
"""


def _stat_tile(label: str, value: Any, caption: str) -> str:
    return f"<div class=\"stat-tile\"><span>{_e(label)}</span><strong>{_compact_number(value)}</strong><p>{_e(caption)}</p></div>"


def _theme_cards(themes: list[dict[str, Any]]) -> str:
    if not themes:
        return ""
    cards = []
    for theme in themes[:6]:
        cards.append(
            "<article class=\"theme-card\">"
            f"<h3>{_e(theme.get('name', 'Theme'))}</h3>"
            f"<p>{_e(theme.get('summary', 'A recurring pattern in your conversations.'))}</p>"
            f"<p><strong>Why it matters:</strong> {_e(theme.get('why_it_matters', 'It shows where AI gave you repeated leverage.'))}</p>"
            "</article>"
        )
    return "".join(cards)


def _bar_chart(rows: list[Any], title: str) -> str:
    normalized = _normalize_rows(rows)[:12]
    if not normalized:
        return "<p>No dated messages yet.</p>"
    width = 760
    height = 320
    padding = 44
    max_value = max(value for _, value in normalized) or 1
    slot = (width - padding * 2) / len(normalized)
    bars = []
    labels = []
    for index, (label, value) in enumerate(normalized):
        bar_height = (height - padding * 2) * value / max_value
        x = padding + index * slot + slot * 0.16
        y = height - padding - bar_height
        bars.append(f"<rect x='{x:.1f}' y='{y:.1f}' width='{slot * 0.68:.1f}' height='{bar_height:.1f}' rx='10' fill='{THEME_COLORS[index % len(THEME_COLORS)]}' />")
        labels.append(f"<text x='{x + slot * 0.34:.1f}' y='{height - 16}' text-anchor='middle' fill='rgba(255,255,255,.72)' font-size='13'>{_e(_short_label(label))}</text>")
        labels.append(f"<text x='{x + slot * 0.34:.1f}' y='{y - 8:.1f}' text-anchor='middle' fill='#fffaf0' font-size='14' font-weight='700'>{value}</text>")
    return f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='{_e(title)}'>{''.join(bars + labels)}</svg>"


def _spark_bars(rows: list[Any], title: str) -> str:
    normalized = _normalize_rows(rows)
    if not normalized:
        return "<p>No hourly data yet.</p>"
    width = 760
    height = 260
    padding = 28
    max_value = max(value for _, value in normalized) or 1
    slot = (width - padding * 2) / len(normalized)
    bars = []
    for index, (label, value) in enumerate(normalized):
        bar_height = max(5, (height - padding * 2) * value / max_value) if value else 4
        x = padding + index * slot
        y = height - padding - bar_height
        opacity = 0.32 + 0.68 * (value / max_value if max_value else 0)
        bars.append(f"<rect x='{x:.1f}' y='{y:.1f}' width='{max(4, slot * 0.48):.1f}' height='{bar_height:.1f}' rx='4' fill='#00d2ff' opacity='{opacity:.2f}'><title>{_e(label)}: {value}</title></rect>")
    ticks = "".join(
        f"<text x='{padding + hour * slot:.1f}' y='{height - 6}' text-anchor='middle' fill='rgba(255,255,255,.58)' font-size='12'>{hour}</text>"
        for hour in (0, 6, 12, 18, 23)
    )
    return f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='{_e(title)}'>{''.join(bars)}{ticks}</svg>"


def _donut_chart(rows: list[Any], title: str) -> str:
    normalized = _normalize_rows(rows)[:6]
    total = sum(value for _, value in normalized)
    if total <= 0:
        return "<p>No platform data yet.</p>"
    radius = 72
    circumference = 2 * math.pi * radius
    offset = 0.0
    circles = []
    legend = []
    for index, (label, value) in enumerate(normalized):
        length = circumference * value / total
        color = THEME_COLORS[index % len(THEME_COLORS)]
        circles.append(
            f"<circle cx='110' cy='110' r='{radius}' fill='none' stroke='{color}' stroke-width='28' "
            f"stroke-dasharray='{length:.2f} {circumference - length:.2f}' stroke-dashoffset='{-offset:.2f}' transform='rotate(-90 110 110)' />"
        )
        offset += length
        legend.append(f"<div class='rank-row'><span><b style='color:{color}'>●</b> {_e(label)}</span><strong>{value}</strong></div>")
    return f"<div style='display:grid;grid-template-columns:220px 1fr;gap:20px;align-items:center'><svg viewBox='0 0 220 220' role='img' aria-label='{_e(title)}'>{''.join(circles)}<text x='110' y='105' text-anchor='middle' fill='#fffaf0' font-size='28' font-weight='800'>{total}</text><text x='110' y='130' text-anchor='middle' fill='rgba(255,255,255,.65)' font-size='13'>messages</text></svg><div class='rank-list'>{''.join(legend)}</div></div>"


def _ranked_list(title: str, rows: list[Any], unit: str) -> str:
    normalized = _normalize_rows(rows)[:8]
    if not normalized:
        return ""
    items = "".join(f"<div class='rank-row'><span>{_e(label)}</span><strong>{value} {_e(unit)}</strong></div>" for label, value in normalized)
    return f"<h3>{_e(title)}</h3><div class='rank-list'>{items}</div>"


def _word_cloud(rows: list[Any]) -> str:
    normalized = _normalize_rows(rows)[:28]
    if not normalized:
        return "<p>No recurring terms yet.</p>"
    max_value = max(value for _, value in normalized) or 1
    spans = []
    for index, (label, value) in enumerate(normalized):
        size = 0.9 + 1.2 * (value / max_value)
        color = THEME_COLORS[index % len(THEME_COLORS)]
        spans.append(f"<span style='font-size:{size:.2f}rem;border-color:{color};'>{_e(label)}</span>")
    return f"<div class='word-cloud'>{''.join(spans)}</div>"


def _trophy(label: str, value: str, caption: str) -> str:
    return f"<div class='trophy'><span>{_e(label)}</span><strong>{_e(value)}</strong><p>{_e(caption)}</p></div>"


def _bullet_list(items: list[str]) -> str:
    if not items:
        return "<p>No patterns yet.</p>"
    return "<ul class='bullet-list'>" + "".join(f"<li>{_e(item)}</li>" for item in items[:8]) + "</ul>"


def _numbered_cards(items: list[str]) -> str:
    if not items:
        return "<p>No items yet.</p>"
    cards = []
    for index, item in enumerate(items[:8], start=1):
        cards.append(f"<article class='number-card'><b>{index}</b><p>{_e(item)}</p></article>")
    return f"<div class='number-grid'>{''.join(cards)}</div>"


def _busiest_day_text(analysis: dict[str, Any]) -> str:
    busiest = analysis.get("busiest_day") or {}
    if not busiest:
        return "Not enough date data"
    return f"{busiest.get('date')} / {busiest.get('messages')} messages"


def _longest_conversation_text(analysis: dict[str, Any]) -> str:
    longest = analysis.get("longest_conversation") or {}
    if not longest:
        return "Not enough thread data"
    return f"{longest.get('title')} / {longest.get('messages')} messages"


def _normalize_rows(rows: list[Any]) -> list[tuple[str, int]]:
    normalized = []
    for row in rows:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            try:
                normalized.append((str(row[0]), int(row[1])))
            except (TypeError, ValueError):
                continue
        elif isinstance(row, dict):
            label = row.get("label") or row.get("name") or row.get("date") or row.get("key")
            value = row.get("value") or row.get("count") or row.get("messages")
            try:
                normalized.append((str(label), int(value)))
            except (TypeError, ValueError):
                continue
    return normalized


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        elif value not in (None, "", [], {}):
            merged[key] = value
    return merged


def _compact_number(value: Any) -> str:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return str(value)
    if number >= 1_000_000:
        return f"{number / 1_000_000:.1f}M"
    if number >= 10_000:
        return f"{number / 1_000:.1f}K"
    return f"{number:,}"


def _short_label(label: str) -> str:
    if len(label) <= 7:
        return label
    if len(label) == 7:
        return label
    return label[-5:] if "-" in label else label[:7]


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def analysis_json_script(analysis: dict[str, Any], insights: dict[str, Any] | None = None) -> str:
    return json.dumps({"analysis": analysis, "insights": insights or {}}, ensure_ascii=False)

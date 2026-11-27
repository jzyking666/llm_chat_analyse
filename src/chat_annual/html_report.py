from __future__ import annotations

import html
import json
import math
from .report_details import details_html
from typing import Any


THEME_COLORS = ["#ff8a00", "#00d2ff", "#fc5c7d", "#9cff6e", "#f9f871", "#b388ff"]


def render_html_report(analysis: dict[str, Any], llm_insights: dict[str, Any] | None = None) -> str:
    insights = _fallback_insights(analysis)
    if llm_insights:
        insights = _deep_merge(insights, llm_insights)

    year = analysis.get("year") or "全部年份"
    title = insights.get("year_title") or f"Chat Annual: {year}"
    tagline = insights.get("tagline") or "A local-first recap of your AI conversations."
    persona = insights.get("persona") or {}
    share_card = insights.get("share_card") or {}

    return f"""<!doctype html>
<html lang="zh-CN">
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
        {_stat_tile("消息总量", analysis.get("total_messages", 0), "已整理的对话消息")}
        {_stat_tile("会话数量", analysis.get("total_conversations", 0), "档案中的独立会话")}
        {_stat_tile("活跃天数", analysis.get("active_days", 0), "留下对话记录的日子")}
        {_stat_tile("显式提问", analysis.get("user_questions", 0), "用户消息中含问号的条数")}
      </div>
    </section>

    <section class="section-card persona-card reveal">
      <div>
        <p class="eyebrow">你的 AI 使用足迹 / Your AI Persona</p>
        <h2>{_e(persona.get("name", "The Curious Builder"))}</h2>
        <p>{_e(persona.get("description", "You returned to AI as a thinking partner for questions, projects, and decisions."))}</p>
      </div>
      <div class="vibe-meter">
        <span>使用印象</span>
        <strong>{_e(insights.get("vibe", "Curious builder energy"))}</strong>
      </div>
    </section>

    <section class="section-card narrative reveal">
      <p class="eyebrow">对话里的故事</p>
      <h2>从记录回看这一年</h2>
      <p>{_e(insights.get("narrative_summary", "Your archive shows a pattern of recurring questions, practical experiments, and AI-assisted reflection."))}</p>
    </section>

    <section class="split-grid reveal">
      <article class="section-card chart-card">
        <p class="eyebrow">使用节奏</p>
        <h2>对话如何分布在各个月份</h2>
        {_bar_chart(analysis.get("month_series") or analysis.get("months") or [], "每月消息量")}
      </article>
      <article class="section-card chart-card">
        <p class="eyebrow">一天之中</p>
        <h2>你最常使用 AI 的时段</h2>
        {_spark_bars(analysis.get("hour_series") or [], "小时分布（UTC）")}
      </article>
    </section>

    <section class="section-card reveal">
      <p class="eyebrow">主题</p>
      <h2>那些反复回到的话题</h2>
      <div class="theme-grid">
        {_theme_cards(insights.get("themes") or [])}
      </div>
    </section>

    <section class="split-grid reveal">
      <article class="section-card chart-card">
        <p class="eyebrow">工具选择</p>
        <h2>使用过的平台与模型</h2>
        {_donut_chart(analysis.get("platforms") or [], "平台分布")}
        {_ranked_list("常用模型", analysis.get("models") or [], "messages")}
      </article>
      <article class="section-card chart-card">
        <p class="eyebrow">词语线索</p>
        <h2>对话中反复出现的词</h2>
        {_word_cloud(analysis.get("top_terms") or [])}
      </article>
    </section>

    <section class="split-grid reveal">
      <article class="section-card">
        <p class="eyebrow">记录之最</p>
        <h2>留在档案中的小记录</h2>
        <div class="trophy-list">
          {_trophy("最活跃的一天", _busiest_day_text(analysis), "这一天的消息数量最多。")}
          {_trophy("最长的会话", _longest_conversation_text(analysis), "这段会话积累了最多消息。")}
          {_trophy("平均会话长度", str(analysis.get("average_messages_per_conversation", 0)), "条消息 / 会话")}
          {_trophy("助手与用户消息比", str(analysis.get("assistant_to_user_ratio", 0)), "助手消息数 / 用户消息数")}
        </div>
      </article>
      <article class="section-card">
        <p class="eyebrow">值得留意</p>
        <h2>记录里浮现的规律</h2>
        {_bullet_list(insights.get("surprising_patterns") or [])}
      </article>
    </section>

    <section class="section-card reveal">
      <p class="eyebrow">积累与进展</p>
      <h2>记录能够支持的收获</h2>
      {_numbered_cards(insights.get("achievements") or [])}
    </section>

    <section class="section-card reveal">
      <p class="eyebrow">下一步</p>
      <h2>从回顾走向行动</h2>
      {_numbered_cards(insights.get("recommendations") or [])}
    </section>

    <section class="share-wrap reveal">
      <article class="share-card">
        <p>我的 AI 对话回顾</p>
        <h2>{_e(share_card.get("headline", "My AI year had receipts"))}</h2>
        <strong>{_e(str(share_card.get("stat_value", analysis.get("total_messages", 0))))}</strong>
        <span>{_e(share_card.get("stat_label", "条消息"))}</span>
        <small>{_e(share_card.get("subhead", "Questions, projects, patterns, and a little chaos."))}</small>
      </article>
    </section>

    <section class="privacy-note reveal">
      <p><strong>隐私说明：</strong> {_e(insights.get("privacy_note", "Generated locally. LLM analysis only uses message samples when explicitly enabled."))}</p>
      <p>由 Chat Annual 生成。数据分析默认在本地完成。</p>
    </section>
    {details_html(analysis, insights)}
  </main>
  <script>{_script()}</script>
</body>
</html>
"""


def _fallback_insights(analysis: dict[str, Any]) -> dict[str, Any]:
    from .local_insights import local_insights
    return local_insights(analysis)


def _css() -> str:
    return """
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

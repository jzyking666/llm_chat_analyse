"""A portable, progressively enhanced conversation recap. All archive text is escaped."""
from html import escape
from pathlib import Path

from .local_insights import local_insights
from .report_details import details_html


def e(value):
    return escape(str(value), quote=True)


def asset(name):
    return Path(__file__).with_name(name).read_text(encoding='utf-8')


def reading_css():
    return asset('recap.css')


def cassette(year, track):
    return f'''<div class="art" aria-hidden="true"><div class="cassette">
      <div class="tape-label"><b>CHAT ANNUAL</b><em>{e(year)}</em></div>
      <div class="tape-window"><i></i><span></span><i></i></div>
      <div class="tape-foot"><b>{e(track)}</b><span>SIDE A</span></div>
      </div></div>'''


def source_note(item):
    date = (item.get('date') or '')[:10]
    return ' · '.join(e(part) for part in (date, item.get('platform'), item.get('ref')) if part)


def evidence_panel(story, shown=()):
    rows = []
    for item in story.get('evidence', []):
        quote = f'<blockquote>{e(item["text"])}</blockquote>' if item.get('text') and item['ref'] not in shown else ''
        rows.append(f'<li>{e(item.get("title", ""))}{quote}<small>{source_note(item)}</small></li>')
    return (f'<details class="proof"><summary>看看依据</summary><ol>{"".join(rows)}</ol>'
            f'<p>{e(story.get("caveat", ""))}</p></details>')


def story_page(story):
    kind = story['kind']
    section = {'revision':'改稿现场', 'return':'话题返场', 'deep_thread':'长镜头', 'decision':'选择现场',
               'pivot':'换个频道', 'phrase':'高频台词', 'busy_day':'日历特写',
               'toolbox':'双平台对照', 'reviewed':'AI 解读 · 已复核', 'model':'AI 解读 · 待核对'}
    label = section.get(kind, '原声片段')
    sources = [s for s in story.get('evidence', []) if s.get('text')]
    visual = ''
    featured = []
    if sources:
        if kind in ('revision', 'return', 'deep_thread', 'decision'):
            featured = [sources[0], sources[-1]] if len(sources) > 1 else sources
        else:
            featured = sources[:1]
        excerpts = ''.join(f'<li><small>{source_note(item)}</small><blockquote>{e(item["text"])}</blockquote></li>'
                           for item in featured)
        visual = f'<aside class="quote-slip"><h3>对话摘录</h3><ul>{excerpts}</ul></aside>'
    metric = story.get('metric')
    fact = (f'<p class="metric"><b>{e(metric)}</b> {e(story.get("metric_label",""))}</p>'
            if metric else '')
    proof = evidence_panel(story, {item['ref'] for item in featured})
    return (label, story['title'], f'<p class="lead">{e(story["body"])}</p>{fact}{proof}', visual)


def rhythm(analysis):
    months = analysis.get('month_series', [])[-12:]
    if not months:
        return '<div class="slip"><h3>记录时间</h3><p>这些消息没有可用的月份。</p></div>'
    peak = max(int(n) for _, n in months) or 1
    rows = ''.join(f'<li><time>{e(month)}</time><i style="--size:{round(int(n)/peak*100)}%"></i><b>{e(n)}</b></li>'
                   for month, n in months)
    return f'<aside class="slip"><h3>每月消息数</h3><ul class="levels">{rows}</ul><small>最近 {len(months)} 个有记录的月份 · UTC · 含双方发言</small></aside>'


def render_reading_report(analysis, provided=None, *, workspace=False):
    insights = {**local_insights(analysis), **(provided or {})}
    editorial = insights.get('editorial', {})
    stories = editorial.get('stories', [])
    findings = editorial.get('findings', [])
    recap = insights.get('annual_recap', {})
    mode = insights.get('coverage', {}).get('mode', 'local')
    first = (analysis.get('first_message_at') or '')[:10]
    last = (analysis.get('last_message_at') or '')[:10]
    year = analysis.get('year') or (first[:4] if first and first[:4] == last[:4] else '')
    period = f'{first} — {last}' if first and last else '部分记录缺少日期'
    pages = []

    def add(label, title, copy, visual='', tone='cream'):
        pages.append((label, title, copy, visual, tone))

    # A genuine quotation makes the cover recognisable even for a very small archive.
    moments = recap.get('moments', [])
    opening = next((m for m in moments if m.get('quote')), None)
    cover_quote = ''
    if opening:
        cover_quote = f'<figure class="opening"><figcaption>{e(opening["label"])} · {e(opening["ref"])}</figcaption><blockquote>{e(opening["quote"])}</blockquote></figure>'
    add('开场', '你的对话混音带', f'<p class="period">{e(period)} · {"本地分析" if mode == "local" else "AI 分析"}</p>{cover_quote}'
        + (f'<small>{e(insights["tagline"])}</small>' if '演示' in str(insights.get('tagline', '')) else ''),
        cassette(year or 'MIX', opening.get('title','') if opening else ''), 'purple')

    stats = ''.join(f'<div><dt>{label}</dt><dd>{int(analysis.get(key,0)):,}</dd></div>' for key, label in
                    [('user_messages', '条用户消息'), ('total_conversations', '段对话'), ('active_days', '个有记录的活跃日')])
    add('收录清单', '这盘磁带有多长？', f'<dl class="stats">{stats}</dl><small>统计范围为这次选中的记录。</small>',
        rhythm(analysis), 'ice')

    # Interleave a reviewed interpretation with the local scenes that give it context.
    highlights = []
    if stories:
        highlights.append(stories[0])
    if findings:
        highlights.append(findings[0])
    highlights.extend(stories[1:])
    highlights.extend(findings[1:3])
    for index, story in enumerate(highlights):
        tone = ('peach', 'mint', 'cream')[index % 3] if story['kind'] not in ('model', 'reviewed') else 'lilac'
        add(*story_page(story), tone=tone)
    if mode != 'local' and not findings:
        add('AI 解读', '模型读到了什么？', f'<p class="lead">{e(insights.get("narrative_summary",""))}</p>'
            f'<p>{e(insights.get("coverage",{}).get("note",""))}</p>', tone='lilac')

    themes = recap.get('themes', [])[:3]
    if themes:
        entries = ''.join(f'<li><b>{e(t["name"])}</b><p>{e(t["summary"])}</p><details><summary>查看例句</summary>'
                          f'<p>{e(t["why_it_matters"])}</p></details></li>' for t in themes)
        intents = ''.join(f'<li><span>{e(row["name"])}</span><b>{e(row["messages"])} 条</b></li>' for row in recap.get('intents', [])[:5])
        add('主题曲目', '你常把什么带进对话？', f'<ol class="tracklist">{entries}</ol>',
            f'<aside class="slip"><h3>提问方式</h3><ul class="counts">{intents}</ul><small>按用户原话中的词语匹配，一条可以命中多类。</small></aside>', 'mint')

    lines = editorial.get('keepsake', [])
    if lines:
        lyrics = ''.join(f'<li><blockquote>{e(line["text"])}</blockquote><small>{e(line["title"])} · {e(line["ref"])}</small></li>' for line in lines)
        add('原声采样', '如果由你自己写片尾词', f'<ul class="lyrics">{lyrics}</ul><small>从 {len(lines)} 段会话各摘一句，保留你的措辞。</small>', tone='purple')
    award = next((s for s in stories if s['kind'] in {'return','phrase','revision','deep_thread','decision'}), None)
    award_names = {'decision':'最佳定案瞬间', 'return':'最佳返场', 'phrase':'最上口台词', 'revision':'最佳剪辑', 'deep_thread':'最长连载'}
    actions = ''.join(f'<li>{e(a)}</li>' for a in insights.get('recommendations', [])[:2])
    card = ''
    if award:
        subject = next((s.get('title') for s in award.get('evidence', []) if s.get('title')), '')
        card = (f'<aside class="award"><div aria-hidden="true">✷</div><small>本次对话纪念票</small>'
                f'<h3>{award_names[award["kind"]]}</h3><p>{e(subject)}</p><b>{e(award["metric"])} {e(award["metric_label"])}</b>'
                f'{evidence_panel(award)}</aside>')
    add('片尾', '下一次，接着聊', f'<ul class="actions">{actions}</ul>'
        f'<details class="proof method"><summary>完整分析与来源</summary><p>{e(insights.get("privacy_note",""))}</p>{details_html(analysis,insights)}</details>',
        card, 'butter')

    sections = []
    for index, (label, title, copy, visual, tone) in enumerate(pages, 1):
        tag = 'h1' if index == 1 else 'h2'
        sections.append(f'<section class="slide {tone}" id="p{index}" aria-labelledby="t{index}">'
                        f'<div class="spread"><div class="copy"><p class="label">{e(label)}</p>'
                        f'<{tag} id="t{index}" tabindex="-1">{e(title)}</{tag}>{copy}</div>{visual}</div></section>')
    back = '<a href="/">返回工作台</a>' if workspace else ''
    options = ''.join(f'<option value="{i}">{e(label)}</option>' for i,(label,*_) in enumerate(pages,1))
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(year)} 对话混音带 · Chat Annual</title><style>{reading_css()}</style></head>
<body><header><b>◉　Chat Annual</b>{back}<button id="print" hidden>打印全册</button></header>
<main>{''.join(sections)}</main>
<nav id="player" hidden aria-label="报告翻页"><button id="prev" aria-label="上一页">←</button>
<label><span id="position" aria-live="polite"></span><select id="chapters" aria-label="跳至章节">{options}</select></label>
<button id="next">下一页 →</button></nav>
<script>{asset('recap.js')}</script></body></html>'''

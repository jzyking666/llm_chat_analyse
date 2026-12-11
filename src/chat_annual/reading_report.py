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


def month_print(months, year):
    """A radial print of the latest twelve recorded months, clockwise from the top."""
    spokes = []
    if months:
        maximum = max(count for _, count in months) or 1
        for index in range(96):
            group = index * len(months) // 96
            month, count = months[group]
            # Keep the central eye empty. Length outside the eye is proportional to count.
            height = 29 * count / maximum
            new_group = index == 0 or group != (index - 1) * len(months) // 96
            spokes.append(f'<i class="ray{" start" if new_group else ""}" style="--angle:{index * 3.75}deg;'
                          f'--length:{height:.2f}%;--step:{index // 8};--band:{group % 4}"></i>')
        caption = '自正上方顺时针，每束对应一个有记录的月份。线条越长，收录的消息越多。'
    else:
        caption = '这次收录的消息缺少可用日期。'
    number = e(year) if year else '●'
    return (f'<figure class="month-print"><div class="plate" aria-hidden="true"><div class="print-wheel">'
            f'<div class="rays">{"".join(spokes)}</div><span class="eye">{number}</span></div></div>'
            f'<figcaption><b>对话年轮</b><span>{caption}</span></figcaption></figure>')


def role_print(analysis):
    total = int(analysis.get('total_messages', 0))
    user = int(analysis.get('user_messages', 0))
    assistant = int(analysis.get('assistant_messages', 0))
    other = max(0, total - user - assistant)
    first = 100 * user / max(1, total)
    second = 100 * (user + assistant) / max(1, total)
    caption = f'用户消息 {user} 条，助手回复 {assistant} 条'
    if other:
        caption += f'，其他角色 {other} 条'
    return (f'<figure class="month-print"><div class="plate" aria-hidden="true">'
            f'<div class="role-ring" style="--user:{first:.3f}%;--replies:{second:.3f}%"></div>'
            f'<span class="eye">{total}</span></div><figcaption><b>发言构成</b>'
            f'<span>{caption}。本次记录缺少日期，按收录的消息角色绘制。</span></figcaption></figure>')


def source_note(item):
    date = (item.get('date') or '')[:10]
    return ' · '.join(e(part) for part in (date, item.get('platform'), item.get('ref')) if part)


def evidence_panel(story):
    rows = []
    for item in story.get('evidence', []):
        quote = f'<blockquote>{e(item["text"])}</blockquote>' if item.get('text') else ''
        rows.append(f'<li><b>{e(item.get("title", ""))}</b>{quote}<small>{source_note(item)}</small></li>')
    return (f'<details class="proof"><summary>看看依据</summary><ol>{"".join(rows)}</ol>'
            f'<p>{e(story.get("caveat", ""))}</p></details>')


def story_page(story):
    labels = {
        'portrait': '提问画像', 'signature': '跨会话的提问方式', 'revision': '改稿现场',
        'return': '重访', 'deep_thread': '最长的讨论', 'decision': '选择现场', 'pivot': '转折',
        'phrase': '口头禅', 'busy_day': '日历特写', 'toolbox': '双平台对照',
        'reviewed': 'AI 解读 · 已复核', 'model': 'AI 解读 · 待核对',
    }
    kind = story['kind']
    label = labels.get(kind, '对话特写')
    if kind == 'synthesis':
        label = {'pattern': '跨会话的主线', 'tradeoff': '你的取舍', 'change': '一次转变',
                 'episode': '一次选择'}.get(story.get('lens'), 'AI 解读')
    if story.get('experiment'):
        visual = (f'<aside class="margin-note"><h3>留给下一次的问题</h3><p>{e(story["experiment"])}</p>'
                  f'<div><h4>这次能看到哪一步</h4><small>{e(story["caveat"])}</small></div></aside>')
    else:
        evidence_count = len({item.get('ref') for item in story.get('evidence', []) if item.get('ref')})
        value = story.get('metric') or str(evidence_count)
        unit = story.get('metric_label') if story.get('metric') else '条可回看的来源'
        visual = (f'<aside class="number-print"><div class="contour" aria-hidden="true"><i></i><i></i><i></i></div>'
                  f'<div class="numeral"><strong>{e(value)}</strong><span>{e(unit or "")}</span></div></aside>')
    return label, story['title'], f'<p class="lead">{e(story["body"])}</p>{evidence_panel(story)}', visual


def rhythm(months):
    if not months:
        return '<aside class="margin-note"><h3>月度分布</h3><p>这批记录缺少可用日期。</p></aside>'
    peak = max(count for _, count in months) or 1
    bars = []
    for index, (month, count) in enumerate(months):
        bars.append(f'<li><button type="button" class="month-bar" aria-label="{e(month)}，{e(count)} 条消息" '
                    f'data-month="{e(month)}" data-count="{e(count)}" style="--size:{count/peak:.4f};--step:{index}">'
                    f'<i></i><small>{e(month[-2:])}</small></button></li>')
    month, count = max(months, key=lambda item: item[1])
    table = ''.join(f'<li><span>{e(month)}</span><b>{e(n)}</b></li>' for month,n in months)
    return (f'<figure class="histogram"><figcaption><h3>每月消息数</h3><output aria-live="polite" '
            f'id="month-value">{e(month)}　{e(count)} 条</output></figcaption><ul class="bars">{"".join(bars)}</ul>'
            f'<details class="chart-table"><summary>查看 {len(months)} 个月的数值</summary><ul>{table}</ul></details>'
            f'<small>最近 {len(months)} 个有记录的月份 · UTC · 含所有角色的发言</small></figure>')


def coverage_warning(coverage):
    account = coverage.get('account_read') or {}
    unread, warnings = account.get('unread') or [], account.get('warnings') or []
    if not (unread or warnings):
        return ''
    read, selected = e(account.get('read', 0)), e(account.get('selected', 0))
    limited = f'，其中 {len(warnings)} 段正文可能不完整' if warnings else ''
    items = ''.join(f'<li><b>{e(row.get("title") or "未命名会话")}</b> · {e(row.get("reason") or fallback)}</li>'
                    for records, fallback in ((unread, '未读入'), (warnings, '部分正文'))
                    for row in records)
    return (f'<details class="coverage-warning"><summary>已读入所选 {selected} 段中的 {read} 段{limited}</summary>'
            f'<ul>{items}</ul></details>')


def render_reading_report(analysis, provided=None, *, workspace=False):
    insights = {**local_insights(analysis), **(provided or {})}
    editorial = insights.get('editorial', {})
    stories = editorial.get('stories', [])
    findings = editorial.get('findings', [])
    signatures = editorial.get('signatures', [])
    portrait = editorial.get('portrait') or {}
    recap = insights.get('annual_recap', {})
    coverage = insights.get('coverage', {})
    mode = coverage.get('mode', 'local')
    first = (analysis.get('first_message_at') or '')[:10]
    last = (analysis.get('last_message_at') or '')[:10]
    year = analysis.get('year') or (first[:4] if first and first[:4] == last[:4] else '')
    period = f'{first} — {last}' if first and last else '记录日期未知'
    months = [(str(month), int(n)) for month, n in analysis.get('month_series', [])[-12:]]
    pages = []

    def add(label, title, copy, visual='', tone='paper'):
        pages.append((label, title, copy, visual, tone))

    opening = portrait or next(iter(findings or signatures), {})
    deck = (f'<p class="cover-deck">{e(opening["title"])}</p>' if opening.get('title') else '')
    demo = str(insights.get('tagline', ''))
    demo_note = f'<small class="demo">{e(demo)}</small>' if '演示' in demo else ''
    add('封面', '对话年鉴', f'{deck}<p class="period"><time>{e(period)}</time>'
        f'<span>{"本地分析" if mode == "local" else "AI 分析"}</span></p>{demo_note}{coverage_warning(coverage)}',
        month_print(months, year) if months else role_print(analysis), 'cover')

    if portrait:
        add(*story_page(portrait), tone='portrait')

    # Older saved reports can have reviewed findings but no portrait.
    highlights = (findings + signatures[:1] if mode in ('ai', 'professional') else findings[:2] + signatures[:2])
    highlights += stories[:1 if highlights else 3]
    for index, story in enumerate(highlights):
        if story.get('title') == portrait.get('title'):
            continue
        add(*story_page(story), tone=('paper', 'green', 'amber')[index % 3])
    if mode != 'local' and not findings:
        add('AI 解读', '模型读到了什么？', f'<p class="lead">{e(insights.get("narrative_summary",""))}</p>'
            f'<p>{e(coverage.get("note",""))}</p>', tone='paper')

    stats = []
    for key, label in [('user_messages', '条用户消息'), ('total_conversations', '段对话'), ('active_days', '个活跃日')]:
        value = '未知' if key == 'active_days' and not first else f'{int(analysis.get(key, 0)):,}'
        stats.append(f'<div><dt>{label}</dt><dd>{value}</dd></div>')
    meter = ''
    if mode == 'ai':
        usage = coverage.get('usage', {})
        tokens = (f"本次输入 {usage.get('prompt_tokens', '未返回')}、输出 {usage.get('completion_tokens', '未返回')} token。"
                  if coverage['requests'] else '本次复用本机缓存。' if coverage['cache_hits'] else '本次没有可发送的用户节选。')
        meter = (f'<details class="proof"><summary>模型用量</summary><p>材料覆盖 {e(coverage["sampled_threads"])} 段会话、'
                 f'{e(coverage["messages"])} 条用户节选，实际请求 {e(coverage["requests"])} 次。{e(tokens)}</p></details>')
    add('月历', '这些对话，发生在什么时候？', f'<dl class="stats">{"".join(stats)}</dl>'
        f'<small>统计范围为本次读入的记录。</small>{meter}', rhythm(months), 'calendar')

    themes = recap.get('themes', [])[:3]
    if themes:
        entries = ''.join(f'<li><b>{e(t["name"])}</b><p>{e(t["summary"])}</p><details><summary>查看例句</summary>'
                          f'<p>{e(t["why_it_matters"])}</p></details></li>' for t in themes)
        intents = ''.join(f'<li><span>{e(row["name"])}</span><b>{e(row["messages"])} 条</b></li>'
                          for row in recap.get('intents', [])[:5])
        visual = (f'<aside class="margin-note"><h3>你怎样发问</h3><ul class="counts">{intents}</ul>'
                  '<small>按用户原话中的词语匹配，一条可以命中多类。</small></aside>') if intents else ''
        add('主题', '你常把什么带进对话？', f'<ol class="tracklist">{entries}</ol>', visual, 'green')

    actions = ''.join(f'<li>{e(action)}</li>' for action in insights.get('recommendations', [])[:2])
    lines = editorial.get('keepsake', [])
    lyrics = ''.join(f'<li><blockquote>{e(line["text"])}</blockquote><small>{e(line["title"])} · {e(line["ref"])}</small></li>' for line in lines)
    samples = f'<details class="proof"><summary>如果由你自己写片尾词</summary><ul>{lyrics}</ul></details>' if lines else ''
    award = next((item for item in stories if item['kind'] in {'return', 'phrase', 'revision', 'deep_thread', 'decision'}), {})
    award_names = {'decision':'定案时刻', 'return':'话题返场', 'phrase':'常说的一句', 'revision':'改稿时刻', 'deep_thread':'最长连载'}
    subject = next((item.get('title') for item in award.get('evidence', []) if item.get('title')), '')
    card_title = award_names.get(award.get('kind'), '对话留念')
    card = (f'<aside class="postcard"><div class="stamp" aria-hidden="true">✳</div><small>{e(period)}</small>'
            f'<h3>{e(card_title)}</h3><p>{e(subject or opening.get("title", ""))}</p>'
            f'<b>{e(award.get("metric", ""))} {e(award.get("metric_label", ""))}</b>'
            f'<div class="postmark">Chat Annual</div><button class="card-print" type="button" hidden>打印这张纪念卡</button></aside>')
    add('后记', '留给下一次对话', f'<ul class="actions">{actions}</ul>{samples}'
        f'<details class="proof method"><summary>完整分析与来源</summary><p>{e(insights.get("privacy_note", ""))}</p>'
        f'{details_html(analysis, insights)}</details>', card, 'closing')

    sections = []
    for index, (label, title, copy, visual, tone) in enumerate(pages, 1):
        tag = 'h1' if index == 1 else 'h2'
        sections.append(f'<section class="slide {tone}" id="p{index}" aria-labelledby="t{index}">'
                        f'<div class="spread"><div class="copy"><p class="label">{e(label)}</p>'
                        f'<{tag} id="t{index}" tabindex="-1">{e(title)}</{tag}>{copy}</div>{visual}</div></section>')
    back = '<a href="/">返回工作台</a>' if workspace else ''
    options = ''.join(f'<option value="{i}">{e(label)}</option>' for i, (label, *_) in enumerate(pages, 1))
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(year)} 对话年鉴 · Chat Annual</title><style>{reading_css()}</style></head>
<body><header><b><i aria-hidden="true">✳</i> Chat Annual</b>{back}<button id="print" hidden>打印全册</button></header>
<main>{''.join(sections)}</main>
<nav id="player" hidden aria-label="报告翻页"><progress id="playhead" aria-label="阅读进度"></progress>
<label><span id="position" aria-live="polite"></span><select id="chapters" aria-label="跳至章节">{options}</select></label>
<div class="turn"><button id="prev" aria-label="上一页">←</button><button id="next">下一页 →</button></div></nav>
<script>{asset('recap.js')}</script></body></html>'''

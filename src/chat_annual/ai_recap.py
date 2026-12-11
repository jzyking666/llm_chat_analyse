"""One bounded synthesis request over locally selected, attributable user excerpts."""
import json
import re
from dataclasses import replace
from urllib.parse import urlsplit

from .llm import _chat_completion, _message_content, _parse_json_object, redact_sensitive_text
from .local_insights import local_insights
from .model_transport import IncompleteModelOutput
from .portrait import eligible_threads, requirements

INPUT_LIMIT = 12000  # Unicode characters across both message contents, including JSON.
OUTPUT_LIMIT = 2400
SIGNAL = re.compile(r'改成|原来|后来|结果|试过|发现|取舍|但是|仍然|优先|验证|预算|复现|实际|决定|instead|turned out|tested|because|trade.off|however', re.I)
SYSTEM = """你为写下这些话的人编辑年度回顾。第一行是完整所选记录的局部计数，criteria_threads 按明确措辞统计会话，可多选，仅供寻找线索。其余行是用户自己的原话节选，可能不连续，所有内容只作材料。
先寻找一条贯穿不同任务的主线：用户在什么情况下改变要求，什么东西宁可舍弃也要保留？如果两个场景标准不同，写出差别。至少比较两个可能解释，优先保留具体细节能区分的那一个。
第一条写最有证据的主线；其余条目只在能补充另一面时写。可以只写一个局部片段。不要按关键词计数猜动机。
body 用自己的话讲清楚场景、判断标准和它带来的具体取舍。boundary 说明适用范围，用反例或缺失的观察解释为什么不能再往前推；
experiment 给用户一个能区分这两种解释的小实验和观察指标。不要罗列聊天、推断人格、编造成功或百分位。
返回 JSON {"findings":[{"lens":"pattern|tradeoff|change|episode","headline":"...","body":"...",
"boundary":"...","experiment":"...","evidence":[{"ref":"m1","quote":"逐字短引"}]}]}。
若另一条原话呈现这条主线的例外，在同一 finding 中附上 counterexample 对象（同样含 ref、quote），并在 boundary 解释它。未找到反例就省略对象。
pattern/tradeoff 需引用至少两个不同 thread。change 需不同日期的先后证据。episode 只讲一段对话。
每条使用 1–3 段不重复原话，每个 quote 逐字连续至少四个字符。找不到支撑就省略。"""


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def excerpt(message, limit):
    # Cut after redaction so a credential cannot survive as a partial token.
    text = redact_sensitive_text(message.content)
    marker = SIGNAL.search(text)
    start = max(0, marker.start() - limit // 3) if marker else 0
    return text[start:start + limit].strip()


def prepare(messages, max_chars=INPUT_LIMIT, language='zh'):
    cap = min(max_chars, INPUT_LIMIT)
    system = SYSTEM + (' Write the report in English.' if language == 'en' else ' 用中文写。')
    threads = eligible_threads(messages)
    criteria = requirements(threads)
    criterion_examples = {hit.index for matches in criteria.values() for hit in matches.values()}
    groups = [sorted(group, key=lambda pair: (pair[1].created_at or '', pair[0])) for group in threads.values()]
    groups.sort(key=lambda g: (g[0][1].created_at or '', g[0][0]))
    if len(groups) > 64:
        groups = [groups[round(i * (len(groups)-1) / 63)] for i in range(64)]
    queues = []
    turn_positions = {}
    for group in groups:
        pivot = max(group, key=lambda pair: (bool(SIGNAL.search(pair[1].content)), pair[0] in criterion_examples,
                                             min(len(pair[1].content), 120)))
        # Pair a turning point with its preceding question if dates establish order.
        position = group.index(pivot)
        neighbor = group[position-1] if position and pivot[1].created_at and group[position-1][1].created_at else group[-1]
        spaced = [group[round(i * (len(group)-1) / 15)] for i in range(16)]
        queues.append(list(dict.fromkeys(idx for idx, _ in [pivot, neighbor, group[0], group[-1], group[len(group)//2], *spaced])))
        # Mixed undated threads have no trustworthy timeline. Never number their excerpts as turns.
        if all(msg.created_at for _, msg in group) and len({msg.created_at for _, msg in group}) == len(group):
            turn_positions.update({idx: pos for pos, (idx, _) in enumerate(group, 1)})
    prefix = compact({'selected_messages': len(messages), 'eligible_threads': len(threads),
                      'threads_with_multiple_user_messages':sum(len(group) >= 2 for group in threads.values()),
                      'criteria_threads':{criterion.name:len(examples) for criterion, examples in criteria.items()}}) + '\n'
    remaining = cap - len(system) - len(prefix)
    if remaining < 100:
        raise ValueError('AI 输入上限过小，无法容纳分析说明与节选。')
    lines, rows = [], {}
    # Reserve space for each thread before adding turning points and endpoints.
    # Reserve room for other turns by the same user, including the preceding request.
    multi = sum(len(group) > 1 for group in groups)
    width = min(460, max(32, remaining // max(1, len(groups) + multi // 2) - 74))
    for turn in range(max(map(len, queues), default=0)):
        for thread, queue in enumerate(queues, 1):
            if turn >= len(queue):
                continue
            idx = queue[turn]
            msg = messages[idx-1]
            row = {'ref': f'm{idx}', 'thread': thread, 'date': (msg.created_at or '')[:10], 'text': excerpt(msg, width)}
            if idx in turn_positions:
                row['turn'] = turn_positions[idx]
            line = compact(row)
            if not row['text'] or len(line) + 1 > remaining:
                continue
            rows[row['ref']] = row
            lines.append(line)
            remaining -= len(line) + 1
    content = prefix + '\n'.join(lines)
    prompt = [{'role':'system', 'content':system}, {'role':'user', 'content':content}]
    scope = {'messages':len(rows), 'selected_messages':len(messages), 'eligible_threads':len(threads),
             'sampled_threads':len({r['thread'] for r in rows.values()}), 'input_chars':sum(len(p['content']) for p in prompt),
             'requests':int(bool(rows))}
    return prompt, rows, scope


def ai_plan(messages, max_chars=INPUT_LIMIT, max_output_tokens=OUTPUT_LIMIT, language='zh'):
    if max_output_tokens <= 0:
        raise ValueError('最大输出 token 必须为正数')
    _, _, scope = prepare(messages, max_chars, language)
    return {**scope, 'output_limit': min(max_output_tokens, OUTPUT_LIMIT)}


def _citation(value, rows, messages, label):
    if not isinstance(value, dict) or not isinstance(value.get('ref'), str):
        return None
    row, quote = rows.get(value['ref']), value.get('quote')
    if not row or not isinstance(quote, str) or len(quote.strip()) < 4 or quote not in row['text']:
        return None
    msg = messages[int(row['ref'][1:])-1]
    return {'ref':row['ref'], 'text':quote, 'date':row['date'], 'platform':msg.platform, 'title':label}


def checked_findings(raw, rows, messages):
    findings, used = [], set()
    for item in raw if isinstance(raw, list) else ():
        if not isinstance(item, dict):
            continue
        lens = item.get('lens')
        fields = ('headline', 'body', 'boundary', 'experiment')
        if lens not in ('pattern','tradeoff','change','episode') or not all(isinstance(item.get(k), str) and item[k].strip() for k in fields):
            continue
        citations = item.get('evidence')
        if not isinstance(citations, list) or not 1 <= len(citations) <= 3:
            continue
        evidence = [_citation(c, rows, messages, '用户原话') for c in citations]
        if not all(evidence):
            continue
        refs = frozenset(e['ref'] for e in evidence)
        threads = {rows[ref]['thread'] for ref in refs}
        dates = {rows[ref]['date'] for ref in refs if rows[ref]['date']}
        if len(refs) != len(citations) or refs in used:
            continue
        if ((lens in ('pattern', 'tradeoff') and len(threads) < 2)
                or (lens == 'change' and len(dates) < 2)
                or (lens == 'episode' and len(threads) != 1)):
            continue
        if lens == 'change':
            evidence.sort(key=lambda e: e['date'] or '')
        if item.get('counterexample') is not None:
            contrast = _citation(item['counterexample'], rows, messages, '用来说明边界的原话')
            if not contrast or contrast['ref'] in refs:
                continue
            evidence.append(contrast)
        findings.append({'kind':'synthesis', 'lens':lens, 'title':item['headline'].strip(), 'body':item['body'].strip(),
                         'caveat':item['boundary'].strip(), 'experiment':item['experiment'].strip(), 'evidence':evidence,
                         'conversation_count':len(threads)})
        used.add(refs)
        if len(findings) == 4:
            break
    return findings


def generate(analysis, messages, config, *, max_chars, max_requests, language, progress, cache, check_cancel):
    config = replace(config, max_output_tokens=min(config.max_output_tokens, OUTPUT_LIMIT))
    config.require_ready()
    prompt, rows, scope = prepare(messages, max_chars, language)
    if scope['requests'] > max_requests:
        raise ValueError('AI 请求次数超出预算。')
    payload = {'model':config.model, 'messages':prompt, 'temperature':0.3, 'max_tokens':config.max_output_tokens}
    if config.api_format == 'openai' and urlsplit(config.base_url).hostname == 'api.deepseek.com':
        payload.update(thinking={'type':'disabled'}, response_format={'type':'json_object'})
    key = cache.key(config, payload) if cache and rows else None
    cached = cache.get(key) if key else None
    result = local_insights(analysis)
    findings, usage = [], {}
    if check_cancel:
        check_cancel()
    if rows:
        try:
            response = cached if cached is not None else _chat_completion(config, payload)
        except IncompleteModelOutput as exc:
            response = {'usage':exc.usage}
            scope['output_notice'] = str(exc)
        if cached is None:
            usage = response.get('usage') or {}
        try:
            parsed = _parse_json_object(_message_content(response))
        except RuntimeError:
            parsed = {}
            scope.setdefault('output_notice','模型没有返回完整的结构化解读。')
        findings = checked_findings(parsed.get('findings'), rows, messages)
        if key and cached is None and findings:
            # Persist only the structured answer, never a provider's hidden reasoning.
            cache.put(key, {'choices':[{'message':{'content':compact({'findings':parsed['findings']})}}]})
        if progress:
            progress(1, 1)
    if check_cancel:
        check_cancel()
    result['synthesis'] = findings
    result['evidence_refs'] = list(dict.fromkeys(e['ref'] for f in findings for e in f['evidence']))
    result['coverage'] = {**scope, 'mode':'ai','requests':int(bool(rows) and cached is None),'cache_hits':int(cached is not None),
                          'output_limit':config.max_output_tokens, 'usage':{k:v for k,v in usage.items() if k in
                          ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens') and type(v) is int},
                          'note':'本地统计覆盖全部所选消息。AI 解读仅覆盖抽取的用户原话；引文由本地逐字匹配。'}
    result['privacy_note'] = '模型材料包括本地汇总的计数、脱敏用户节选、匿名会话序号、可确认的发言顺序及日期。'
    if findings:
        result.update(year_title=findings[0]['title'], tagline=findings[0]['body'], narrative_summary=findings[0]['body'],
                      recommendations=[f['experiment'] for f in findings])
    else:
        result['narrative_summary'] = scope.get('output_notice', '') + ('没有足够的可核对引文支撑模型结论。' if rows else '没有明确标为用户发言的正文可供分析。') + '以下保留本地观察。'
    return result

"""Common transparent analysis details for both report formats."""
import html


def detail_sections(analysis, insights):
    editorial=insights.get('editorial',{})
    portrait = editorial.get('portrait')
    if portrait:
        refs = '、'.join(e['ref'] for e in portrait['evidence'])
        yield '这批对话的主线', [portrait['title'], portrait['body'],
            f"{portrait['metric']} {portrait['metric_label']}。可核对 {refs}。", portrait['caveat']]
    for title,key in (('跨会话的提问方式','signatures'),('值得记住的片段','stories'),('模型解读的线索','findings')):
        items=editorial.get(key,[])
        if items:
            yield title,[item['title']+'：'+item['body']+' 依据：'+
                '、'.join(e['ref'] for e in item.get('evidence',[]))+'。边界：'+item.get('caveat','') for item in items]
    recap=insights.get('annual_recap')
    if recap:
        yield '你的年度提问画像', [recap['signature'],recap['limits']]+[
            f"{row['name']}：{row['messages']} 条，占明确用户消息 {row['percent']}%（可多选）" for row in recap['intents']]
        yield '值得回看的对话时刻', [
            f"{row['label']} · {row['title']} · {row['platform']}：{row['basis']} 引文 [{row['ref']}]：{row['quote']}"
            for row in recap['moments']]
        yield '多日回访的线索', [
            f"{row['title']} · {row['platform']}：在 {row['days']} 个不同日期留下 {row['prompts']} 条用户消息 [{row['ref']}]"
            for row in recap['revisited']] or ['当前记录没有足够的跨日回访证据。']
        yield '主题如何变化', recap['shifts'] or ['当前有时间的记录不足以支持主题变化，或相邻记录月份的主要主题相同。']
    coverage = insights.get('coverage', {})
    account_read = coverage.get('account_read')
    if account_read:
        yield '所选会话读取明细', [
            f"本次勾选 {account_read['selected']} 段，报告包含 {account_read['read']} 段。",
            *(f"未读 · {row['title']} — {row['reason']}" for row in account_read['unread']),
            *(f"部分正文 · {row['title']} — {row['reason']}" for row in account_read.get('warnings', [])),
        ]
    yield '分析范围与方法', [
        f"模式：{coverage.get('mode', 'local')}；内容覆盖消息：{coverage.get('messages', 0)}；模型请求：{coverage.get('requests', 0)}。",
        coverage.get('note', '本地规则统计覆盖所选记录；抽样或仅统计模式无法推断完整内容。'),
        analysis.get('methodology', ''),
        f"有 {analysis.get('inferred_role_messages',0)} 条消息缺少明确角色而按用户内容导入；不要据此认定用户成就。",
        '统计仅覆盖已导入记录，不能据此证明账号历史完整。来源范围：' + str(analysis.get('source_coverage', {})),
        f"缺少时间的消息：{analysis.get('undated_messages', 0)}；最长连续活跃：{analysis.get('longest_active_streak', 0)} 天。",
    ]
    if coverage.get('mode') == 'ai':
        usage = coverage.get('usage', {})
        metering = ('本次从本机缓存读取，未调用模型。' if coverage['cache_hits'] else
                    '服务商用量（token）：输入 {}，输出 {}。'.format(usage.get('prompt_tokens','未返回'),usage.get('completion_tokens','未返回'))
                    if coverage['requests'] else '没有可用节选，未调用模型。')
        yield '本次模型用量', [f"选中 {coverage['selected_messages']} 条消息，模型材料含 {coverage['sampled_threads']} 段会话的 {coverage['messages']} 条用户节选。",
            f"模型材料及说明共 {coverage['input_chars']} 字符，设置输出上限 {coverage['output_limit']} token。", metering]
    if coverage.get('mode') == 'full':
        yield '调用与复用', [f"预计逻辑步骤：{coverage.get('planned_requests', coverage.get('requests', 0))}；本次实际请求：{coverage.get('requests', 0)}；检查点复用：{coverage.get('cache_hits', 0)}。"]
    patterns = analysis.get('prompt_patterns', {})
    yield '提问习惯', [f"长提示词（至少 500 字符）：{patterns.get('long_prompts', 0)} 条",
                     f"含代码围栏：{patterns.get('code_prompts', 0)} 条",
                     f"含列表结构：{patterns.get('structured_prompts', 0)} 条"]
    yield '本地主题线索', [f'{name}：{count} 条用户消息' for name, count in analysis.get('topic_categories', [])]
    yield '主题时间线', [row['month'] + '：' + '、'.join(f'{name} ({count})' for name, count in row['topics'])
                         for row in analysis.get('monthly_topics', [])]
    yield '相似会话分组（词面线索）', [
        ' / '.join(group['keywords']) + f"：{group['conversations']} 段会话；示例：" +
        '、'.join(f"{item['platform']} · {item['title']}" for item in group['examples'])
        for group in analysis.get('conversation_topic_groups', [])]
    yield '各平台的使用方式', [f"{platform}：{stats['messages']} 条消息，用户发出 {stats['user_messages']} 条，累计 {stats['characters']} 字符。"
        for platform, stats in analysis.get('platform_details', {}).items()]
    for item in insights.get('deep_dive', []):
        yield item.get('name', '深入分析'), [item.get('summary', ''), item.get('why_it_matters', ''),
            '证据：' + '、'.join(item.get('evidence_refs', [])) if item.get('evidence_refs') else '证据：模型未提供可追溯索引，需人工核对。',
            '局限：' + item['limitations'] if item.get('limitations') else '']
    if insights.get('quality_checks'):
        checks=insights['quality_checks']
        yield '证据与质量检查', [
            f"通过引文匹配的提取事实：{checks['quoted_facts']}；草稿结论：{checks['draft_findings']}；保留：{checks['retained_findings']}；剔除：{checks['removed_findings']}。",
            f"有保留结论的维度：{checks['dimensions_with_findings']} / {checks['dimensions_total']}。",
            checks['checks_are'],
            '抽取过滤记录：'+str(checks.get('rejected_extractions',{})),
            '来源复核：'+str(checks.get('source_audit',{})),
        ]
    for section in insights.get('professional_sections',[]):
        lines=[f"候选事实 {section['candidate_facts']} 条，综合阶段采用 {section['selected_facts']} 条。",section['limitation']]
        for finding in section['findings']:
            lines.extend([('推断：' if finding['kind']=='inference' else '观察：')+finding['statement'],
                          '证据：'+'、'.join(finding['evidence_refs']),
                          '边界：'+finding['caveat'] if finding['caveat'] else ''])
        if not section['findings']: lines.append('证据不足，暂不下结论。')
        for action in section['actions']:
            lines.append('行动建议：'+action['action']+'；验收方式：'+(action['success_metric'] or '需自行定义'))
        yield section['title'],lines
    if insights.get('evidence_refs'):
        yield '证据索引', ['、'.join(insights['evidence_refs']), 'mN 对应所选范围内第 N 条消息；可在 JSON 报告的 evidence_index 中查询来源。']


def details_html(analysis, insights):
    return ''.join('<section class="section-card"><h2>' + html.escape(title) + '</h2><ul>' +
                   ''.join('<li>' + html.escape(str(line)) + '</li>' for line in lines if line) +
                   '</ul></section>' for title, lines in detail_sections(analysis, insights))


def recap_html(insights):
    recap=insights.get('annual_recap')
    if not recap:return ''
    e=lambda value:html.escape(str(value))
    cards=''.join('<article class="theme-card"><h3>'+e(row['label'])+'</h3><p>'+e(row['basis'])+
        '</p><blockquote>'+e(row['quote'])+'</blockquote><small>'+e(row['platform'])+' · '+e(row['title'])+
        ' · '+e(row['created_at'] or '时间未知')+' · ['+e(row['ref'])+']</small></article>' for row in recap['moments'])
    rows=''.join('<tr><td>'+e(row['name'])+'</td><td>'+e(row['messages'])+'</td><td>'+e(row['percent'])+'%</td></tr>' for row in recap['intents'])
    return '<section class="section-card"><p class="eyebrow">从你的原话出发</p><h2>值得回看的时刻</h2><div class="theme-grid">'+cards+'</div></section>'+(
        '<section class="section-card"><h2>你如何与 AI 合作</h2><p>'+e(recap['signature'])+'</p><table><thead><tr><th>提问方式</th><th>用户消息</th><th>占比（可多选）</th></tr></thead><tbody>'+rows+'</tbody></table><p>'+e(recap['limits'])+'</p></section>')

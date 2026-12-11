"""Choose notable archive events before writing a retrospective about them."""
from collections import Counter, defaultdict
from statistics import median
import re

from .models import parse_datetime
from .local_insights import topic_matches
from .llm import redact_sensitive_text
from .portrait import conversation_portrait


def select_stories(messages):
    users=[(i,m) for i,m in enumerate(messages,1) if m.role=='user' and m.content.strip() and not m.metadata.get('role_inferred')]
    groups=defaultdict(list);days=defaultdict(list);months=defaultdict(Counter);platforms=defaultdict(list)
    def clean(value,n=160):return redact_sensitive_text(str(value))[:n]
    def quote(pair):
        i,m=pair
        return {'ref':f'm{i}','text':clean(m.content),'platform':clean(m.platform,60),
                'title':clean(m.title or '未命名会话',80),'date':m.created_at}
    for pair in users:
        i,m=pair;groups[(m.platform,m.conversation_id)].append(pair)
        platforms[m.platform].append(pair)
        dt=parse_datetime(m.created_at)
        if dt:
            days[dt.date().isoformat()].append(pair)
            months[dt.strftime('%Y-%m')].update(topic_matches(m.content))
    candidates=[]
    def add(kind,title,body,metric,label,pairs,score,caveat=''):
        candidates.append({'kind':kind,'title':title,'body':body,'metric':str(metric),'metric_label':label,
            'evidence':[quote(p) for p in pairs[:3]],'score':score,'caveat':caveat or '只描述所选聊天记录，不推断现实中的完成情况。'})
    # Look for a second brief that actually specifies an edit. A repeated
    # “continue” on its own doesn't tell us what the user wanted to change.
    edit_pattern = re.compile(r'删掉|保留|换成|改成|缩短|去掉|收得|\b(?:replace|shorten|remove|rewrite)\b', re.I)
    edits = []
    decisions = []
    compare = re.compile(r'对比|比较|优缺点|二选一|\b(?:compare|versus|vs)\b', re.I)
    choice = re.compile(r"(?:^|[。！？.!?]\s*)(?:这次|最后|那就|那|我|我决定|I(?:’|')ll |let(?:’|')s )?(?:我选(?:择)?|决定用|先用|先保留|就选|选用|go with|settle on)\s*([\w+-]{2,36})", re.I)
    for thread in groups.values():
        dated = sorted((p for p in thread if p[1].created_at), key=lambda p: p[1].created_at)
        for previous, revision in zip(dated, dated[1:]):
            matches = edit_pattern.findall(revision[1].content[:160])
            if matches and previous[1].content != revision[1].content:
                edits.append((len(set(matches)), previous, revision))
            picked = choice.search(revision[1].content[:160])
            if picked and compare.search(previous[1].content) and not re.search(r'[？?]|是否|要不要', revision[1].content[:picked.end()+16]):
                option = picked.group(1)
                if option.casefold() in previous[1].content.casefold():
                    decisions.append((option, previous, revision))
    if decisions:
        option, first, second = decisions[0]
        add('decision', f'你选了「{clean(option,36)}」',
            f'翻回「{clean(first[1].title or "未命名会话",60)}」，前一问还在比较方案，下一条用户发言已经点了名。两句读在一起，刚好留下选择发生的那一刻。',
            '', '选择现场', [first, second], 105, '记录能确认当时表达的选择，实际采用情况仍需回到后续记录核对。')
    if edits:
        _, previous, revision = max(edits, key=lambda row: row[0])
        label = clean(revision[1].title or previous[1].title or '未命名会话', 60)
        add('revision', '第二稿，你点名改了哪里？',
            f'在「{label}」里，把连续两次发言放在一起读，后一条给出了具体的修改要求。',
            '', '改稿现场', [previous, revision], 98,
            '按这段会话中有时间的用户消息排序。同一会话可能有分支，两次发言之间也可能有助手回复。')
    if groups:
        key,items=max(groups.items(),key=lambda row:len(row[1]))
        if len(items)>=3:
            label=clean(next((m.title for _,m in items if m.title),'这段会话'),70)
            share=round(len(items)/len(users)*100)
            add('deep_thread','有些问题，你没有停在第一问',f'「{label}」里，你发出了 {len(items)} 条消息，占本次用户发言的 {share}%。从开头到后续提问，这段记录适合连起来读。',
                len(items),'次用户发言',[items[0],items[-1]],80+min(len(items),30),'消息多表示互动深入，不等于问题已解决；分支也可能被计入。')
    returns=[]
    for key,items in groups.items():
        dated=sorted((p for p in items if parse_datetime(p[1].created_at)),key=lambda p:parse_datetime(p[1].created_at))
        for first,second in zip(dated,dated[1:]):
            gap=(parse_datetime(second[1].created_at).date()-parse_datetime(first[1].created_at).date()).days
            if gap>=7:returns.append((gap,first,second))
    if returns:
        gap,first,second=max(returns,key=lambda item:item[0])
        label=clean(first[1].title or second[1].title or '这段会话',70)
        add('return','这个话题，还有下一集',f'「{label}」里，两次相邻的用户发言相隔 {gap} 天。你后来又把它翻了出来。下面是间隔前后的原话。',gap,'天后再次出现',[first,second],95,
            '只计算这段会话的记录间隔，不能据此判断期间没有继续处理该问题。')
    if len(days)>=2:
        day,items=max(days.items(),key=lambda row:len(row[1]))
        if len(items)>=3:
            typical=median(len(rows) for rows in days.values())
            add('busy_day','把日历翻到这一天',f'{day}，你留下 {len(items)} 条用户消息，涉及 {len({(m.platform,m.conversation_id) for _,m in items})} 段会话。记录中活跃日的中位数是 {typical:g} 条。',len(items),'条用户消息',[items[0],items[-1]],70,
                '按 UTC 日期统计；消息量不是使用时长或效率。')
    ranked_months=[]
    for month,counts in sorted(months.items()):
        ranking=counts.most_common()
        if ranking and ranking[0][1]>=2 and (len(ranking)==1 or ranking[0][1]>ranking[1][1]):
            ranked_months.append((month,ranking[0]))
    for before,after in zip(ranked_months,ranked_months[1:]):
        if before[1][0]!=after[1][0]:
            pairs=[]
            for month,(theme,_) in (before,after):
                pairs.append(next(p for p in users if p[1].created_at and p[1].created_at.startswith(month) and theme in topic_matches(p[1].content)))
            add('pivot','你的问题，换了一个方向',f'{before[0]} 的主要主题线索是「{before[1][0]}」（{before[1][1]} 条），到 {after[0]} 变成「{after[1][0]}」（{after[1][1]} 条）。',after[0],'新的章节',pairs,85,
                '关键词规则识别；只比较有足够记录且首位无并列的月份，不证明兴趣或能力发生变化。')
            break
    if len(users)>=3:
        longest=max(users,key=lambda p:len(p[1].content));length=len(longest[1].content)
        typical=median(len(m.content) for _,m in users)
        if length>=120 and length>=typical*2:
            add('long_prompt','这次，你把背景交代得很认真',f'这一条提问写了 {length} 字符；本次用户消息长度的中位数为 {typical:g} 字符。它适合作为你提供上下文的一个例子。',length,'字符的上下文',[longest],65,
                '字符数包含粘贴资料和代码，不直接代表提示词质量。')
    phrases=('继续','详细一点','举个例子','为什么','对比一下','帮我整理','改成','再来')
    repeated=[(phrase,sum(phrase in m.content for _,m in users)) for phrase in phrases]
    phrase,count=max(repeated,key=lambda p:p[1]) if users else ('',0)
    if count>=3:
        add('phrase',f'你的对话里，常有一句「{phrase}」',f'{len(users)} 条明确用户消息中，{count} 条出现了「{phrase}」。这是一条可观察的语言习惯，不是性格标签。',count,'次出现在用户消息中',
            [p for p in users if phrase in p[1].content][:2],75)
    affinities=[]
    for platform,items in platforms.items():
        counts=Counter(name for _,m in items for name in topic_matches(m.content))
        ranking=counts.most_common()
        if len(items)>=3 and ranking and ranking[0][1]>=2 and (len(ranking)==1 or ranking[0][1]>ranking[1][1]):
            theme,hits=ranking[0]
            affinities.append((platform,theme,hits,len(items),next(p for p in items if theme in topic_matches(p[1].content))))
    if len(affinities)>=2:
        first=affinities[0];second=next((item for item in affinities[1:] if item[1]!=first[1]),None)
        if second:
            a,b=first,second
            add('toolbox','同一张桌上，几种不同的工具',f'{clean(a[0],60)} 的 {a[3]} 条用户消息中，有 {a[2]} 条命中「{a[1]}」；{clean(b[0],60)} 的 {b[3]} 条里，有 {b[2]} 条命中「{b[1]}」。不同窗口里，你留下了不一样的问题。',
                len(platforms),'个平台留下记录',[a[4],b[4]],72,
                '只描述导入样本中的关键词分布，不代表平台能力、效率或用户有意分工。')
    # Different stories may share a source; avoid presenting identical source sets
    # as several separate discoveries on a small archive.
    chosen=[];seen=set()
    for item in sorted(candidates,key=lambda s:-s['score']):
        key=tuple(sorted(e['ref'] for e in item['evidence']))
        if key in seen:continue
        seen.add(key);chosen.append(item)
        if len(chosen)==5:break
    if not chosen and users:
        pair=users[0]
        add('opening','从这一个问题开始',f'目前有 {len(users)} 条明确用户消息，还不足以挑出稳定的习惯。先留住这一条原话，更多记录导入后再比较。',len(users),'条明确用户消息',[pair],0,
            '小样本只展示原文，不生成使用风格、趋势或人群排名。')
        chosen=candidates[-1:]
    return chosen


def recurring_intents(messages):
    """Surface a repeated way of working only when it spans independent threads."""
    from .annual_recap import INTENTS
    interpretations = {
        '理解与学习': ('你把答案往回追了一步', '这些提问要的是解释或原理。知道答案之后，仍有一个问题值得回答：它为什么成立？'),
        '比较与决策': ('把选项放到同一张桌上', '这些问题都给答案加了一道工序：列出备选，再说明各自要付出的代价。对话在这里充当了比较方案的草稿纸。'),
        '排查与修正': ('问题是怎样暴露出来的？', '报错、失败或修复反复成为话题。在这些记录里，你给 AI 的任务很具体：帮忙定位哪一步出了问题。'),
        '制作与表达': ('你也把聊天框当作草稿本', '写作、翻译或实现的要求在不同对话里重现。你需要的回答有一个共同点：它要成为可以接着修改的东西。'),
        '迭代与追问': ('第一版只是起点', '继续、补细节或再举例的要求，出现在不止一段对话里。拿到第一版回答之后，你还会把它带进下一轮。'),
    }
    hits = defaultdict(list)
    threads = set()
    for index, message in enumerate(messages,1):
        if message.role != 'user' or message.metadata.get('role_inferred') or not message.content.strip():
            continue
        thread = (message.platform, message.conversation_id)
        threads.add(thread)
        for intent, pattern in INTENTS.items():
            if re.search(pattern,message.content,re.I):
                hits[intent].append((thread,index,message))
    candidates = []
    for intent, matches in hits.items():
        examples = {}
        for thread,index,message in matches:
            examples.setdefault(thread,(index,message))
        if len(examples)<2 or len(matches)<3:
            continue
        title, interpretation = interpretations[intent]
        thread_counts = Counter(thread for thread, _, _ in matches)
        dominant, n = thread_counts.most_common(1)[0]
        contexts = list(dict.fromkeys(redact_sensitive_text(m.title)[:40] for _,m in examples.values() if m.title))
        if contexts:
            if n * 3 >= 2 * len(matches) and examples[dominant][1].title:
                main = redact_sensitive_text(examples[dominant][1].title)[:40]
                interpretation += f'这条线索最集中在「{main}」：{len(matches)} 次命中里有 {n} 次来自这里。'
            elif len(contexts) >= 2:
                interpretation += f'从「{contexts[0]}」到「{contexts[1]}」，都能找到这种问法。'
        evidence = [{'ref':f'm{i}','text':redact_sensitive_text(m.content)[:160],
                     'title':redact_sensitive_text(m.title or '未命名会话')[:80],
                     'platform':redact_sensitive_text(m.platform)[:60],'date':m.created_at}
                    for i,m in list(examples.values())[:3]]
        candidates.append((len(examples),len(matches),{
            'kind':'signature','title':title,'body':interpretation,
            'metric':f'{len(examples)} / {len(threads)}','metric_label':'段会话中出现',
            'caveat':f'共 {len(matches)} 条用户发言命中「{intent}」词语规则。仅描述所选记录中的提问方式。','evidence':evidence}))
    candidates.sort(key=lambda row:row[:2],reverse=True)
    return [row[2] for row in candidates[:2]]


def assemble_editorial(messages,analysis,insights,mode):
    if mode!='local':insights['model_evidence_refs']=list(insights.get('evidence_refs',[]))
    if 'annual_recap' not in insights:
        from .annual_recap import annual_recap
        insights['annual_recap']=annual_recap(messages,analysis)
    if not insights.get('recommendations'):
        insights['recommendations']=insights['annual_recap']['actions']
    stories=select_stories(messages)
    # Audited findings take precedence; raw discarded drafts never enter stories.
    findings=insights.pop('synthesis', []) if mode=='ai' else []
    if mode=='professional':
        ledger={f['id']:f for f in insights.get('evidence_ledger',[])}
        for section in insights.get('professional_sections',[]):
            for finding in section['findings'][:1]:
                evidence=[e for fid in finding['fact_ids'] for e in ledger.get(fid,{}).get('evidence',[])]
                sources = {e.get('conversation') for e in evidence if e.get('conversation')}
                findings.append({'kind':'reviewed','conversation_count':len(sources),'title':finding.get('headline') or section['title'],'body':finding['statement'],
                    'evidence':[{'ref':e['ref'],'text':e['quote'],'platform':e['platform'],'date':e['date'],'title':'原文证据'} for e in evidence[:3]],
                    'caveat':finding.get('caveat') or section['limitation'],'metric':'','metric_label':'模型分析 · 已复核'})
        findings.sort(key=lambda f:f['conversation_count'],reverse=True)
    elif mode=='full':
        for item in insights.get('deep_dive',[])[:4]:
            refs=item.get('evidence_refs',[])
            if refs:
                findings.append({'kind':'model','title':item['name'],'body':item['summary'],
                    'evidence':[{'ref':r,'text':'','platform':'','date':None,'title':'来源索引'} for r in refs[:3]],
                    'caveat':item.get('limitations') or '模型推断，引用存在不等于结论已经过语义复核。','metric':'','metric_label':'模型解读 · 待核对'})
    keepsake = conversation_keepsake(messages)
    signatures = recurring_intents(messages)
    portrait = conversation_portrait(messages)
    insights['editorial']={'version':4,'portrait':portrait,'signatures':signatures,'stories':stories,'findings':findings,'keepsake':keepsake,
        'note':'先筛选可计算的事件，再组织叙述；本地观察和模型解读分别标注。'}
    observations = ([portrait] if portrait else []) + signatures + stories
    refs=list(dict.fromkeys(insights.get('evidence_refs',[])+insights['annual_recap'].get('evidence_refs',[])+[e['ref'] for s in observations for e in s['evidence']]+[e['ref'] for e in keepsake]))
    insights['evidence_refs']=refs
    if mode=='local':
        lead=next(iter(observations),None)
        insights['year_title']=lead['title'] if lead else '这段记录，值得慢慢翻'
        insights['tagline']='你的问题、回访，以及那些没有停在第一问的对话。'
        insights['narrative_summary']=lead['body'] if lead else '当前没有明确的用户消息，先保留用量统计，不生成个人故事。'
        insights['surprising_patterns']=[s['body'] for s in stories[:3]]
        insights['share_card'].update(headline=insights['year_title'],subhead='基于所选记录的本地回顾')
    return insights


def conversation_keepsake(messages):
    """One user's line per thread, choosing the most represented threads first."""
    threads = defaultdict(list)
    for index, message in enumerate(messages, 1):
        if message.role != 'user' or message.metadata.get('role_inferred'):
            continue
        if message.content.strip():
            threads[(message.platform, message.conversation_id)].append((index, message))
    lines = []
    seen = set()
    for thread in sorted(threads.values(), key=len, reverse=True):
        for index, message in thread:
            line = redact_sensitive_text(message.content.strip()).splitlines()[0]
            # Preserve literal punctuation and a legible, standalone first sentence.
            sentence = re.split(r'(?<=[。！？!?])\s*', line, maxsplit=1)[0]
            if len(sentence) < 5 or sentence in seen:
                continue
            seen.add(sentence)
            lines.append({'text':sentence[:96] + ('…' if len(sentence)>96 else ''),
                          'title':redact_sensitive_text(message.title or '未命名会话')[:64],
                          'ref':f'm{index}', 'date':message.created_at})
            break
        if len(lines) == 3:
            break
    return lines

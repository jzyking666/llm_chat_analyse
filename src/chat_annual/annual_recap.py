"""Local, evidence-linked retrospective. No model, personality scoring or population ranks."""
from collections import Counter, defaultdict
import re

from .models import parse_datetime


INTENTS = {
    '理解与学习': r'解释|为什么|原理|学习|教程|\b(explain|learn|why)\b',
    '制作与表达': r'写一|写作|润色|翻译|文案|实现|编写|\b(write|translate|implement)\b',
    '排查与修正': r'报错|错误|修复|失败|调试|不对|\b(debug|error|fix)\b',
    '比较与决策': r'比较|对比|选择|优缺点|推荐|\b(compare|choose|recommend)\b',
    '迭代与追问': r'继续|再来|完善|详细|举例|改成|\b(refine|continue|elaborate)\b',
}


def annual_recap(messages,analysis):
    from .local_insights import topic_matches
    from .llm import redact_sensitive_text
    def clean(text,limit=180):
        return redact_sensitive_text(str(text))[:limit]
    eligible=[(i,m) for i,m in enumerate(messages,1) if m.role=='user' and not m.metadata.get('role_inferred') and m.content.strip()]
    intents=Counter();months=defaultdict(Counter);groups=defaultdict(list);refs=set();topics=defaultdict(list)
    for i,m in eligible:
        groups[(m.platform,m.conversation_id)].append((i,m))
        matches=topic_matches(m.content)
        for name in matches:topics[name].append((i,m))
        for label,pattern in INTENTS.items():
            if re.search(pattern,m.content,re.I):intents[label]+=1
        dt=parse_datetime(m.created_at)
        if dt:
            months[dt.strftime('%Y-%m')].update(matches or ['其他 / 未识别'])
    def evidence(i,m):
        refs.add(f'm{i}')
        return {'ref':f'm{i}','quote':clean(m.content),'title':clean(m.title or '未命名会话',80),
                'platform':m.platform,'created_at':m.created_at}
    moments=[]
    dated=[(i,m) for i,m in eligible if parse_datetime(m.created_at)]
    if dated:
        i,m=min(dated,key=lambda pair:parse_datetime(pair[1].created_at))
        moments.append({'label':'档案中的第一步','basis':'所选记录里最早的、有时间的用户消息',**evidence(i,m)})
    if groups:
        key,items=max(groups.items(),key=lambda item:len(item[1]))
        i,m=items[0]
        moments.append({'label':'你最愿意继续谈的话题','basis':f'这段会话有 {len(items)} 条明确的用户消息，按用户发言数居首。',**evidence(i,m)})
        i,m=max(eligible,key=lambda pair:len(pair[1].content))
        moments.append({'label':'你写得最详细的一次','basis':f'这一条用户消息有 {len(m.content)} 字符。',**evidence(i,m)})
    timeline=[]
    for month,counts in sorted(months.items()):
        top,count=counts.most_common(1)[0]
        timeline.append({'month':month,'theme':top,'messages':count,
                         'basis':'用户消息关键词命中次数；可多主题，不代表能力或兴趣强度'})
    shifts=[]
    for before,after in zip(timeline,timeline[1:]):
        if before['theme']!=after['theme'] and '其他 / 未识别' not in (before['theme'],after['theme']):
            shifts.append(f"{before['month']} 的高频线索是「{before['theme']}」，{after['month']} 是「{after['theme']}」；这是记录内容的变化，不代表个人能力变化。")
    recurrent=[]
    for key,items in sorted(groups.items(),key=lambda item:-len(item[1])):
        days={m.created_at[:10] for _,m in items if m.created_at}
        if len(days)<2:continue
        i,m=items[0]
        recurrent.append({'days':len(days),'prompts':len(items),**evidence(i,m)})
        if len(recurrent)==3:break
    count=len(eligible)
    theme_cards=[]
    for name,items in sorted(topics.items(),key=lambda item:-len(item[1])):
        i,m=items[0];item=evidence(i,m)
        conversations=len({(m.platform,m.conversation_id) for _,m in items})
        theme_cards.append({'name':name,'summary':f'{len(items)} 条明确用户消息，涉及 {conversations} 段会话。',
            'why_it_matters':f"原话线索 [{item['ref']}]：{item['quote']}（关键词分类，不代表语义判断）"})
    lead=intents.most_common(1)
    signature=f'「{lead[0][0]}」是本次记录中最常命中的提问方式：{lead[0][1]} / {count} 条明确用户消息。' if lead else '暂未发现足够明确的提问方式线索。'
    actions=[]
    if recurrent:actions.append('把多日回访的会话整理为项目笔记：记下当前问题、已验证结果和下一次要检查的事项。')
    if intents['排查与修正']:actions.append('为排查类对话补上验证结果：问题是否消失、如何复现、哪些方案无效，方便下次复用。')
    if intents['迭代与追问']:actions.append('把反复追加的要求写进下一次的首条提问，附目标、约束和验收条件，再比较追问次数。')
    if not actions:actions.append('挑选一段最有价值的会话，补写“问题、关键回答、实际验证结果”三行笔记。')
    return {'signature':signature,'eligible_user_messages':count,
        'intents':[{'name':name,'messages':n,'percent':round(n/count*100,1)} for name,n in intents.most_common()],
        'moments':moments,'themes':theme_cards,'timeline':timeline,'shifts':shifts,'revisited':recurrent,'actions':actions,
        'evidence_refs':sorted(refs,key=lambda ref:int(ref[1:])),
        'limits':'基于明确用户消息的本地词语规则，可多选；引文为脱敏截取，不是语义理解、人格判断或已完成成果证明。时间采用 UTC；无时间记录不用于时间变化。'}

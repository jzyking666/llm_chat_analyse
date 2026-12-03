"""Generate a shareable UI preview from explicitly fictional conversations."""
from pathlib import Path
import json
from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.html_report import render_html_report
from chat_annual.llm import LlmConfig
from unittest.mock import patch

ROWS=[
 ('独立项目：把聊天变成手记','deepseek','2026-01-04','我想用 Python 做一个聊天记录分析工具，先解释 JSON 导入应该如何设计。'),
 ('独立项目：把聊天变成手记','deepseek','2026-01-04','继续，先实现格式转换，用户和助手的角色不能弄反。'),
 ('独立项目：把聊天变成手记','deepseek','2026-01-04','继续修复这个错误：中文导入以后乱码了，给我可重复的测试方法。'),
 ('独立项目：把聊天变成手记','deepseek','2026-01-05','再来一个边界情况，重复导入应该怎样去重？'),
 ('独立项目：把聊天变成手记','deepseek','2026-02-18','前面导入的代码我又打开了。继续，我想让它能保留不同平台的会话。'),
 ('独立项目：把聊天变成手记','deepseek','2026-02-18','请对比用 SQLite 和 JSONL 保存记录的优缺点，先不要写代码。'),
 ('独立项目：把聊天变成手记','deepseek','2026-02-18','这次先保留 JSONL。解释这个 API 报错的原因，给出排查步骤。'),
 ('独立项目：把聊天变成手记','deepseek','2026-03-02','继续完善报告。我想看到具体的提问变化，不是一些通用的夸奖。'),
 ('出发前，做一份慢一点的旅行计划','doubao','2026-03-08','推荐一个三天的旅行计划，我更想走街巷、看电影和听音乐，不想一天跑十个景点。'),
 ('出发前，做一份慢一点的旅行计划','doubao','2026-03-09','对比两条旅行路线，留出下雨时在咖啡馆休息的方案。'),
 ('出发前，做一份慢一点的旅行计划','doubao','2026-03-09','推荐几家可以看看书的地方，预算和交通请分开列出来。'),
 ('给未来自己的写作练习','chatgpt','2026-04-05','帮我写一段文章开头。不要宏大的道理，就从桌上那杯已经凉掉的咖啡开始。'),
 ('给未来自己的写作练习','chatgpt','2026-04-05','继续润色，删掉空泛的形容词，保留具体动作。'),
 ('给未来自己的写作练习','chatgpt','2026-04-06','翻译这段文字，同时解释你为什么没有直译这一个句子。'),
 ('给未来自己的写作练习','chatgpt','2026-04-12','再来一个写作版本，把结尾收得轻一点，不要替读者总结情绪。'),
]

def generate():
    messages=[]
    for i,(title,platform,day,text) in enumerate(ROWS):
        messages.append(Message(conversation_id=title,role='user',content=text,platform=platform,title=title,created_at=day+'T10:00:00',id=f'demo-user-{i}'))
        messages.append(Message(conversation_id=title,role='assistant',content='这是用于界面演示的虚构回答，不代表真实对话或完成结果。',platform=platform,title=title,created_at=day+'T10:01:00',id=f'demo-assistant-{i}'))
    analysis,insights=build_report(messages)
    insights['tagline']='虚构记录演示 · 这些问题来自示例，不是任何人的私人聊天。'
    root=Path(__file__).parent
    (root/'local_recap_demo.html').write_text(render_html_report(analysis,insights),encoding='utf-8')
    def example_model(config,payload):
        system=payload['messages'][0]['content']
        if 'Additionally return deep_dive' in system:
            value={'year_title':'从“跑起来”，到“读得懂”','tagline':'模型版结构演示 · 虚构记录与模拟 API 响应，不是实际模型生成结果。',
                'narrative_summary':'项目相关的问题从导入格式、乱码与去重，逐渐走到报告应该呈现怎样的内容。',
                'deep_dive':[{'name':'从“能导入”，到“不想看到通用夸奖”','summary':'你先要求保留角色、修复乱码和去重，后来明确提出想看到具体的提问变化。关注点从数据进入工具，延伸到报告能否读出有意义的东西。',
                    'why_it_matters':'下次测试可以同时检查记录是否完整，以及每条结论是否有原话依据。',
                    'evidence_refs':['m3','m5','m7','m15'],'limitations':'这是对提问内容的解释，不代表项目已经实现或交付。'}],
                'recommendations':['挑三段会话做固定验收样本：一段长会话、一段跨月回访、一段含错误修正的记录。比较报告能否分别指出具体变化。'],
                'evidence_refs':['m3','m5','m7','m15']}
        else:
            records=json.loads(payload['messages'][1]['content'])
            refs=[r['ref'] for r in records if isinstance(r,dict) and 'ref' in r]
            value={'summary':'虚构项目的导入、纠错与报告体验演进。','evidence_refs':refs,
                'scenes':[{'subject':'项目问题的变化','observation':'提问从数据处理延伸到报告体验','before':'角色与乱码','after':'具体的提问变化','open_question':'如何验证报告的质量？','evidence_refs':[r for r in refs if r in {'m3','m5','m7','m15'}]}]}
        return {'choices':[{'message':{'content':json.dumps(value,ensure_ascii=False)}}]}
    with patch('chat_annual.deep_analysis._chat_completion',side_effect=example_model):
        model_analysis,model_insights=build_report(messages,mode='full',config=LlmConfig('demo-only','https://demo.invalid/v1','simulated-model'))
    model_insights['coverage']['note']='此页面使用虚构记录和模拟 API 响应，仅演示模型报告结构，没有访问模型服务。'
    model_insights['privacy_note']='这是虚构数据与模拟模型响应的演示，没有发出网络请求。'
    (root/'model_recap_demo.html').write_text(render_html_report(model_analysis,model_insights),encoding='utf-8')
    grouped={}
    for message in messages:
        group=grouped.setdefault((message.platform,message.conversation_id),{'id':message.conversation_id,'title':message.title,'platform':message.platform,'messages':[]})
        group['messages'].append(message.to_dict())
    (root/'demo_conversations.json').write_text(json.dumps({'demo':'虚构数据，仅供界面预览','conversations':list(grouped.values())},ensure_ascii=False,indent=2),encoding='utf-8')
    return analysis,insights

if __name__=='__main__':generate()

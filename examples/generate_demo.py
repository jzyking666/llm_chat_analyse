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
        value = {'findings':[
            {'lens':'pattern','headline':'你常把“好一点”改写成一个能检查的条件',
             'body':'调试导入时，你要一套能重复跑的测试。改文章时，你把“写得好”拆成了一个编辑动作：删掉形容词，留下动作。两件事的共同点，是你给自己留下了一种判断下一版有没有改好的办法。',
             'boundary':'这些要求都出现在修改环节。仅凭它们，还看不出你在第一次探索问题时也想先定验收条件。',
             'experiment':'下次改一段文字，先写一句你打算怎样验收。改完重读，看看这一句能不能帮你在两个版本间作出选择。',
             'evidence':[{'ref':'m5','quote':'给我可重复的测试方法'},{'ref':'m25','quote':'删掉空泛的形容词，保留具体动作'}]},
            {'lens':'episode','headline':'雨天的咖啡馆，也在行程里',
             'body':'你先给行程设了一条上限：一天别跑十个景点。第二天你又给雨天留了一家可以坐下来的咖啡馆。在这份计划里，走累了或天气变了还能怎么过，比再加一个目的地更重要。',
             'boundary':'记录止于出发前，不能据此判断你最后走了哪条路线。',
             'experiment':'旅行后挑一天，把原计划和真正停留最久的地方放在一起，看看留白用在了哪里。',
             'evidence':[{'ref':'m17','quote':'不想一天跑十个景点'},{'ref':'m19','quote':'留出下雨时在咖啡馆休息的方案'}]}]}
        return {'choices':[{'message':{'content':json.dumps(value,ensure_ascii=False)}}]}
    with patch('chat_annual.ai_recap._chat_completion',side_effect=example_model):
        model_analysis,model_insights=build_report(messages,mode='ai',config=LlmConfig('demo-only','https://demo.invalid/v1','simulated-model'))
    assert len(model_insights['editorial']['findings']) == 2
    model_insights['tagline']='虚构对话与模拟 API 响应 · AI 报告演示'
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

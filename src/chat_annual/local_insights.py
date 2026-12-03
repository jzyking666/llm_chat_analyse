"""Explain deterministic measurements without inventing biographical conclusions."""
from collections import Counter
from datetime import date
import re
from .topic_groups import group_conversations

TOPICS = {
    '编程与开发': ['python', 'javascript', 'typescript', '代码', '编程', 'debug', 'sql', 'git', 'api', '测试'],
    '学习与研究': ['学习', '论文', '解释', '数学', '研究', '课程', 'learn', 'explain', 'research'],
    '写作与表达': ['写作', '润色', '翻译', '文案', '文章', '邮件', 'translate', 'writing', 'email'],
    '工作与规划': ['计划', '工作', '项目', '简历', '面试', '规划', 'planning', 'career', 'resume'],
    '生活与兴趣': ['旅行', '做饭', '运动', '电影', '音乐', '游戏', 'travel', 'recipe', 'fitness'],
}


def topic_matches(text):
    return [name for name,words in TOPICS.items() if any(
        re.search(r'\b'+re.escape(w)+r'\b',text,re.I) if w.isascii() else w in text for w in words)]


def enrich_analysis(analysis, messages):
    user = [m for m in messages if m.role == 'user']
    topics = Counter()
    monthly = {}
    for m in user:
        text = m.content.lower()
        matches = topic_matches(text)
        topics.update(matches or ['其他 / 未识别'])
        if m.created_at:
            monthly.setdefault(m.created_at[:7], Counter()).update(matches or ['其他 / 未识别'])
    days = sorted({m.created_at[:10] for m in messages if m.created_at})
    longest = current = 0
    previous = None
    for day in days:
        value = date.fromisoformat(day)
        current = current + 1 if previous and (value - previous).days == 1 else 1
        longest = max(longest, current)
        previous = value
    platforms = {}
    for message in messages:
        stats = platforms.setdefault(message.platform, {'messages': 0, 'user_messages': 0, 'characters': 0})
        stats['messages'] += 1
        stats['user_messages'] += message.role == 'user'
        stats['characters'] += len(message.content)
    analysis.update({
        'source_coverage': dict(Counter(m.metadata.get('sync_scope', 'imported-files') for m in messages)),
        'conversation_topic_groups': group_conversations(messages),
        'platform_details': platforms,
        'topic_categories': topics.most_common(),
        'monthly_topics': [{'month': month, 'topics': counts.most_common(3)} for month, counts in sorted(monthly.items())],
        'longest_active_streak': longest,
        'undated_messages': sum(not m.created_at for m in messages),
        'inferred_role_messages': sum(bool(m.metadata.get('role_inferred')) for m in messages),
        'user_characters': sum(len(m.content) for m in user),
        'prompt_patterns': {
            'long_prompts': sum(len(m.content) >= 500 for m in user),
            'code_prompts': sum('```' in m.content for m in user),
            'structured_prompts': sum('\n- ' in m.content or '\n1.' in m.content for m in user),
        },
        'methodology': '主题为用户消息关键词规则分类，可多选；相似会话使用 TF-IDF 词面相似度，仅取每会话前 8000 字符的用户文本，不能替代语义分析；时间按 UTC 统计，无时区时间按原值处理；token 数量为字符数除以 4 的粗估。',
    })
    return analysis


def local_insights(analysis):
    topics = analysis.get('topic_categories', [])
    return {
        'year_title': f"我的 AI 对话回顾 · {analysis.get('year') or '全部年份'}",
        'tagline': '从聊天记录里，看见自己的提问、探索与积累。',
        'narrative_summary': f"这份档案包含 {analysis['total_conversations']} 段会话、{analysis['total_messages']} 条消息，"
                             f"其中 {analysis['user_messages']} 条由你发出。记录覆盖 {analysis['active_days']} 个活跃日，"
                             f"最长连续使用 {analysis.get('longest_active_streak', 0)} 天。"
                             '以下主题来自关键词规则，只反映记录中的内容线索。',
        'persona': {'name': '你的使用足迹', 'description': '本地统计描述可观察的使用行为，不据此判断人格或现实中的成就。'},
        'vibe': '本地统计',
        'themes': [{'name': name, 'summary': f'{count} 条用户消息命中该类关键词。',
                    'why_it_matters': '可以回到原会话核对；一条消息可能属于多个主题。'} for name, count in topics[:6]],
        'achievements': [f"留下了 {analysis['user_messages']} 条提问与指令", f"累计 {analysis['active_days']} 个活跃日"],
        'surprising_patterns': [f"有 {analysis.get('undated_messages', 0)} 条消息缺少时间，未计入活跃日和时间分布。"],
        'recommendations': ['选出反复出现的主题，整理成下一步行动。', '回访长会话，区分已完成事项和仅讨论过的建议。'],
        'privacy_note': '本报告完全在本地生成，没有向模型服务发送数据。分享前请检查会话标题与关键词。',
        'share_card': {'headline': '每一次提问，都留下了轨迹', 'subhead': '我的 AI 对话回顾', 'stat_label': '条消息', 'stat_value': str(analysis['total_messages'])},
        'coverage': {'mode': 'local', 'messages': analysis['total_messages'], 'requests': 0},
    }

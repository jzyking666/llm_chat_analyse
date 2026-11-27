import unittest

from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.topic_groups import group_conversations


class LocalTopicTests(unittest.TestCase):
    def test_groups_related_user_conversations_across_platforms(self):
        messages = [
            Message(conversation_id='a', platform='deepseek', role='user', content='Python pandas dataframe analysis'),
            Message(conversation_id='b', platform='doubao', role='user', content='Python pandas dataframe analysis'),
            Message(conversation_id='c', platform='deepseek', role='user', content='旅行 咖啡 电影 城市 探索'),
            Message(conversation_id='c', platform='deepseek', role='assistant', content='Python pandas dataframe analysis'),
        ]
        groups=group_conversations(messages)
        self.assertEqual(groups[0]['conversations'],2)
        self.assertEqual({x['platform'] for x in groups[0]['examples']},{'deepseek','doubao'})
        self.assertEqual(groups[1]['conversations'],1)
        self.assertNotIn('python',groups[1]['keywords'])

    def test_topic_window_does_not_truncate_usage_or_full_analysis_input(self):
        message=Message(conversation_id='a', role='user', content='学习 Python，研究数据。'*2000,
                        metadata={'sync_scope':'har-captured-pages-only'})
        analysis, insights=build_report([message])
        self.assertEqual(analysis['characters'],len(message.content))
        self.assertEqual(analysis['source_coverage'],{'har-captured-pages-only':1})
        self.assertEqual(insights['coverage']['messages'],1)
        self.assertIn('8000',analysis['methodology'])


if __name__=='__main__':
    unittest.main()

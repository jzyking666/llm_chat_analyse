import json
import unittest

from chat_annual.ai_recap import checked_findings, prepare
from chat_annual.models import Message
from chat_annual.pipeline import build_report
from chat_annual.portrait import conversation_portrait
from chat_annual.report_details import detail_sections


def question(thread, text, title, **kwargs):
    return Message(thread, 'user', text, title=title, **kwargs)


class PortraitTests(unittest.TestCase):
    def test_common_standard_with_an_independent_contrast(self):
        messages = [question('a', '请给我一组测试用例。', '给 me@example.com 的试算表'),
                    question('a', '补一下测试用例。', '试算表'),
                    question('b', '请标明出处。', '展览的讲解词'),
                    question('c', '预算最多三百元。', '周末旅行')]
        analysis, insights = build_report(messages)
        portrait = insights['editorial']['portrait']
        self.assertEqual(portrait['metric'], '2 / 3')
        self.assertEqual([e['ref'] for e in portrait['evidence']], ['m1', 'm3', 'm4'])
        self.assertIn('复查', portrait['body'])
        self.assertIn('花费', portrait['body'])
        self.assertNotIn('me@example.com', str(portrait))
        self.assertTrue(all(e['ref'] in insights['evidence_index'] for e in portrait['evidence']))
        sections = dict(detail_sections(analysis, insights))
        self.assertIn(portrait['body'], sections['这批对话的主线'])

    def test_different_archive_changes_lead_and_sample_limits_are_preserved(self):
        messages = [question('a', '旅行只有两天，请按预算安排。', '出发吧'),
                    question('b', '要考虑没有网络时还能怎么用。', '工具选择')]
        portrait = conversation_portrait(messages)
        self.assertIn('条件', portrait['title'])
        self.assertEqual(portrait['metric_label'], '段会话提到现实限制')
        messages[1].content = '写下完整的推导过程。'
        contrasting = conversation_portrait(messages)
        self.assertNotEqual(contrasting['title'], portrait['title'])
        self.assertIn('各有一例', contrasting['caveat'])
        messages[1].metadata['role_inferred'] = True
        self.assertIsNone(conversation_portrait(messages))

    def test_quoted_code_negation_and_one_long_thread_cannot_establish_recurrence(self):
        messages = [question('a', '给出来源。', '一'), question('a','标明出处。','一'),
                    question('b','不需要给出来源。\n> 标明出处\n```\n请给出来源\n```','二')]
        self.assertIsNone(conversation_portrait(messages))

    def test_period_shift_counts_openings_instead_of_turns(self):
        messages = []
        for month, text in [('01','写一段 Python 代码。'), ('08','讲讲旅行和电影。')]:
            for day in range(1, 4):
                messages.append(question(month + str(day), text, '一次提问', created_at=f'2025-{month}-{day:02}'))
        # An old thread with many new turns cannot outweigh new conversations.
        messages.extend(question('011','再分享一段代码。','一次提问',created_at=f'2025-08-{day:02}') for day in range(1, 20))
        portrait = conversation_portrait(messages)
        self.assertIn('从编程与开发到生活与兴趣', portrait['title'])
        self.assertEqual(portrait['metric'], '3 / 3')
        self.assertEqual([e['ref'] for e in portrait['evidence']], ['m1','m4'])
        messages[0].created_at = None
        self.assertNotIn('开场的问题变了', str(conversation_portrait(messages)))

    def test_a_counterexample_must_be_separately_attributable(self):
        messages = [question(str(i), text, '例子') for i, text in enumerate(['请给出来源。','请标明出处。','先给个最简版本。'])]
        _, rows, _ = prepare(messages)
        finding = {'lens':'pattern','headline':'先核查','body':'两处问到了出处。','boundary':'也有只想先看草案的提问。',
                   'experiment':'比较什么时候先看初稿。','evidence':[{'ref':r,'quote':rows[r]['text']} for r in ['m1','m2']]}
        finding['counterexample'] = {'ref':'m3', 'quote':'根本不存在的引文'}
        self.assertFalse(checked_findings([finding], rows, messages))
        finding['counterexample'] = {'ref':'m3', 'quote':rows['m3']['text']}
        insight = checked_findings([finding], rows, messages)[0]
        self.assertEqual(insight['conversation_count'], 2)
        self.assertIn('边界', insight['evidence'][-1]['title'])

    def test_short_undated_threads_can_have_specific_subjects_and_distinct_tasks(self):
        texts = ['PPT 排版修正', '论文PPT制作', 'KDT 算子编译错误', '设计KDT算子实现']
        portrait = conversation_portrait([question(str(i), text, '标题不用参与') for i, text in enumerate(texts)])
        self.assertEqual(portrait['metric'], '4 / 4')
        self.assertIn('PPT 和 KDT', portrait['title'])
        self.assertIn('版面怎么排', portrait['body'])
        self.assertIn('编译环节', portrait['body'])
        self.assertEqual([e['ref'] for e in portrait['evidence']], ['m1','m2','m3','m4'])

    def test_named_subject_fallback_is_attributable_and_selective(self):
        texts = ['怎么理解《牡丹亭》里的梦？', '《牡丹亭》有哪些译本？', '给我做一个表格。']
        self.assertIn('牡丹亭', conversation_portrait([question(str(i),t,'无') for i,t in enumerate(texts)])['title'])
        for texts in (['请帮我','请继续','给我解释一下'], ['HELP 解释“这个问题”','HELP 总结“这个问题”','无'],
                      ['比较 PPT。','比较 PPT。','另一个任务'], ['想学 SQL','运行 SQL','试试 SQL'],
                      ['> 阅读 PPT','```\n阅读 PPT\n```','别的问题']):
            with self.subTest(texts=texts):
                self.assertIsNone(conversation_portrait([question(str(i),t,'KDT 常见问题') for i,t in enumerate(texts)]))

    def test_model_sees_aggregates_of_full_archive_without_titles_and_unreliable_turn_numbers(self):
        messages = [question('a','请给出来源。','秘密标题',created_at='2025-01-01'),
                    question('a','稍后再看看。','秘密标题'),
                    question('b','超出预算时有什么备用方案？','另一个标题',created_at='2025-02-03'),
                    question('b','找到了我的备用方案。','另一个标题',created_at='2025-02-04')]
        prompt, rows, scope = prepare(messages)
        packet = prompt[1]['content']
        summary = json.loads(packet.splitlines()[0])
        self.assertEqual(summary['criteria_threads'], {'核验依据':1, '现实限制':1})
        self.assertEqual(summary['threads_with_multiple_user_messages'], 2)
        self.assertNotIn('秘密标题', packet)
        self.assertNotIn('turn', rows['m1'])
        self.assertEqual(rows['m4']['turn'], 2)
        self.assertLessEqual(scope['input_chars'], 12000)

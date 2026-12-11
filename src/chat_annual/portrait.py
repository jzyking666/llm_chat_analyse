"""Find the requirements a user carries from one conversation to another."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import re

from .llm import redact_sensitive_text
from .local_insights import topic_matches
from .models import Message


@dataclass(frozen=True)
class Criterion:
    name: str
    headline: str
    implication: str
    # Each expression has its own interpretation so the two examples can differ.
    cues: tuple


CRITERIA = (
    Criterion('核验依据', '答案给出来了，你还想知道怎么验', '这两次提问都把复查的方法当成了答案的一部分。', (
        (r'可重复的测试|怎样复现|如何复现|最小复现|怎么验证|如何验证|测试用例|验收条件|\b(?:verify|reproduce|test case)\b', '你要了一种可以再做一次的检查'),
        (r'给出来源|附上出处|原始出处|证据在哪|文献来源|引用来源|标明出处|\b(?:cite sources|original source)\b', '你要求顺着出处查回去'),
        (r'如何判断|怎么判断.{0,10}(?:是否|成功|有效)|判断标准|误差范围|\b(?:success criteria|margin of error)\b', '你追问该按什么标准判断结果'))),
    Criterion('现实限制', '你给“最佳方案”加了条件', '可行性要和建议一起算进去，答案因此缩小到了能实际选择的范围。', (
        (r'预算|总价不超|最多.{0,6}(?:元|块钱)|价格上限|\b(?:budget|spending limit)\b', '你把花费列为条件'),
        (r'离线可用|断网(?:也|时)|没有网络时|\b(?:offline|without internet)\b', '你把没有网络时能否使用也算了进去'),
        (r'截止时间|时间上限|限时|只剩.{0,4}(?:小时|分钟|天)|\b(?:deadline|time limit)\b', '你给方案划出了时间上限'),
        (r'替代路线|备用方案|备选方案|下雨时|雨天方案|\b(?:fallback|backup plan)\b', '你还给条件变化留了备用方案'))),
    Criterion('取舍与编辑', '下一稿该留下什么，你有自己的主意', '这些修改要求其实是取舍标准。照着它们，两版答案就有了可以比对的地方。', (
        (r'删掉|去掉.{1,15}(?:词|段|形容)|精简到|压缩到|\b(?:cut the|remove the|shorten to)\b', '你点出了该删减之处'),
        (r'保留.{1,16}(?:动作|细节|语气|原意|原句|字段|顺序)|保持原意|\bpreserve the\b', '你明确圈出了改动后也要保留的东西'),
        (r'换成.{1,10}(?:表达|口吻|语气)|不要.{0,8}总结情绪|收得.{0,5}(?:轻|短)|\btone (?:softer|down)\b', '你为表达方式定了分寸'))),
    Criterion('举例与推演', '一个结论还不够，你想看它怎样成立', '这些问题都在寻找从结论走回推理的路。', (
        (r'举个例子|举例说明|用.{0,5}例子解释|具体例子|给个反例|\b(?:worked example|counterexample|give an example)\b', '你请对方拿一个例子来检验说法'),
        (r'逐步推导|推导过程|一步步推|证明过程|为什么成立|\b(?:derive|prove it|show the derivation)\b', '你要看中间的推导'),
        (r'解释.{0,12}(?:原因|原理)|背后的原理|为什么会.{1,12}[？?]|\bexplain why\b', '你追问了现象背后的原因'))),
)
CUES = [(criterion, re.compile(pattern, re.I), description)
        for criterion in CRITERIA for pattern, description in criterion.cues]


@dataclass(frozen=True)
class Hit:
    index: int
    message: Message
    description: str
    cue: str

    def evidence(self):
        text = redact_sensitive_text(self.message.content)
        position = max(0, text.casefold().find(self.cue.casefold()))
        start = max(0, position - 50)
        return {'ref': f'm{self.index}', 'text': text[start:start + 160],
                'title': redact_sensitive_text(self.message.title or '未命名会话')[:64],
                'platform': redact_sensitive_text(self.message.platform)[:60], 'date': self.message.created_at}


def eligible_threads(messages):
    threads = defaultdict(list)
    for index, message in enumerate(messages, 1):
        if message.role == 'user' and not message.metadata.get('role_inferred') and message.content.strip():
            threads[(message.platform, message.conversation_id)].append((index, message))
    return threads


def _user_prose(text):
    return re.sub(r'```.*?(?:```|\Z)|^\s*>[^\n]*', ' ', text, flags=re.S | re.M)


def requirements(threads):
    """Keep one attributable example per criterion per thread. Count threads, not keywords."""
    hits = defaultdict(dict)
    for thread, rows in threads.items():
        if all(message.created_at for _, message in rows):
            rows = sorted(rows, key=lambda pair: pair[1].created_at)
        for index, message in rows:
            # Quoted replies and pasted code are poor evidence of the user's requirements.
            prose = _user_prose(message.content)
            for criterion, pattern, description in CUES:
                if thread in hits.get(criterion, {}):
                    continue
                for match in pattern.finditer(prose):
                    if re.search(r'(?:不用|无需|不考虑|不需要|别|不要|without|no need to)\s*$', prose[:match.start()], re.I):
                        continue
                    hits[criterion][thread] = Hit(index, message, description, match.group())
                    break
    return hits


def _context(hit, fallback):
    title = ' '.join(redact_sensitive_text(hit.message.title or '').split())
    return f'在「{title[:24]}」里' if title else fallback


def _grounded_pair(first, second):
    a = _context(first, '在一段会话里')
    b = _context(second, '在另一段会话里')
    if a == b:
        a, b = '在一段会话里', '在另一段会话里'
    if first.description == second.description:
        return f'{a}，{first.description}。{b}，同一个要求又出现了。'
    return f'{a}，{first.description}。{b}，{second.description}。'


def _card(title, body, count, total, label, hits, caveat):
    return {'kind':'portrait', 'title':title, 'body':body, 'metric':f'{count} / {total}',
            'metric_label':label, 'evidence':[hit.evidence() for hit in hits], 'caveat':caveat}


@dataclass
class Period:
    label: str
    theme: str
    total: int
    counts: Counter
    example: Hit

    def share(self, theme):
        return self.counts[theme] / self.total


def _topic_shift(threads):
    # A long project contributes at most once. Give both halves a comparable unit
    # (conversation openings) and keep all conversations of one month on the same side.
    months = defaultdict(list)
    for rows in threads.values():
        if any(not message.created_at for _, message in rows):
            continue
        index, message = min(rows, key=lambda pair: (pair[1].created_at, pair[0]))
        if sum(m.created_at == message.created_at for _, m in rows) != 1:
            continue
        themes = topic_matches(message.content)
        months[message.created_at[:7]].append((themes, Hit(index, message, '', '')))
    ordered = sorted(months)
    if len(ordered) < 2:
        return None
    middle = len(ordered) // 2
    halves = []
    for period in (ordered[:middle], ordered[middle:]):
        rows = [row for month in period for row in months[month]]
        counts = Counter(theme for themes, _ in rows for theme in themes)
        ranking = counts.most_common(2)
        if len(rows) < 3 or not ranking or ranking[0][1] * 3 < 2 * len(rows):
            return None
        if len(ranking) == 2 and ranking[0][1] == ranking[1][1]:
            return None
        theme, _ = ranking[0]
        example = next(hit for themes, hit in rows if theme in themes)
        label = period[0] if len(period) == 1 else f'{period[0]} 至 {period[-1]}'
        halves.append(Period(label, theme, len(rows), counts, example))
    before, after = halves
    if before.theme == after.theme:
        return None
    # Guard against nearly tied leaders flipping on a single thread.
    gain = after.share(after.theme) - before.share(after.theme)
    loss = before.share(before.theme) - after.share(before.theme)
    if min(gain, loss) < 1/3:
        return None
    headline = f'从{before.theme}到{after.theme}，开场的问题变了'
    body = (f'{before.label}，{before.total} 段会话里有 {before.counts[before.theme]} 段以{before.theme}相关问题开场。'
            f'到 {after.label}，这类开场占 {after.counts[before.theme]}/{after.total}，有 {after.counts[after.theme]} 段从{after.theme}谈起。'
            '每段会话各占一票，长对话里的密集追问也不会改变这个方向。')
    return _card(headline, body, after.counts[after.theme], after.total, f'后段会话以{after.theme}开场',
                 [before.example, after.example], '按所选记录的首条用户发言归类，一条可匹配多个主题。'
                 '按有开场记录的月份分两段，只计日期齐全且首条可辨认的会话。')


CONTRASTS = {
    frozenset(('核验依据','现实限制')): ('什么能验证，什么能实行', '一段在问怎样知道结果靠得住，另一段在问条件变了还行不行。它们给出了两种判断方案值不值得用的方法。'),
    frozenset(('取舍与编辑','核验依据')): ('你怎样判断下一版有没有变好？', '可以重做一次检查，也可以把两稿并排看删改。两段对话都让“再好一点”有了具体的比较办法。'),
    frozenset(('现实限制','取舍与编辑')): ('要省下什么，要留下什么', '一处在给方案限定可用的条件，一处在给改稿划出取舍。两次请求都缩小了 AI 替你自由发挥的范围。'),
    frozenset(('举例与推演','核验依据')): ('听懂一个结论，再决定要不要信它', '一个问题往推理的中间走，另一个问题往可核对的依据走。两条路都比单独拿走结论多了一步。'),
    frozenset(('举例与推演','现实限制')): ('有时想弄懂，有时想选定', '一个问题需要看清理由，另一个问题需要知道手头条件允许什么。两次提问有不同的终点。'),
    frozenset(('举例与推演','取舍与编辑')): ('一段拆开来看，一段拿来改写', '推演让解释的来路看得见，改稿让表达更接近具体要求。这两段对话里，你分别请 AI 做了解说和编辑。'),
}


# Names with reliable boundaries can link short, undated questions without guessing at
# Chinese word boundaries. A subject that occurs in every thread cannot distinguish them.
LATIN_NAME = re.compile(r'(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9]*(?:[.+#-][A-Za-z0-9]+)*(?![A-Za-z0-9_])')
QUOTED_NAME = re.compile(r'《([^《》]{2,18})》|「([^「」]{2,18})」|“([^“”]{2,18})”|『([^『』]{2,18})』')
COMMON_NAMES = set('ai llm gpt chatgpt deepseek kimi json html http https url faq ok please help how what why user assistant answer summary text yes no the and for api ui'.split())
SOFTWARE = set('python excel javascript typescript photoshop blender matlab rust docker latex numpy pandas pytorch'.split())
CJK = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]')
GENERIC_PHRASE = re.compile(r'继续|谢谢|可以|帮我|请问|详细|这个|那个|以上|如下|内容|答案|问题|方案|资料|总结|分析|解释|举例|你好|如何|怎么|回答|版本|要求|用户|助手')
TASK_WORDS = (
    ('版面怎么排', re.compile(r'排版|版式|布局|\blayout\b', re.I)),
    ('怎样制作', re.compile(r'制作|做一份|做一个|绘制|\bcreate\b', re.I)),
    ('如何实现', re.compile(r'实现|编写|\bimplement\b', re.I)),
    ('编译环节', re.compile(r'编译|\bcompile\b', re.I)),
    ('哪里出了错', re.compile(r'报错|出错|排错|调试|\bdebug\b', re.I)),
    ('有哪些差别', re.compile(r'比较|对比|区别|\bcompare\b', re.I)),
    ('怎么理解', re.compile(r'原理|为什么|解释|什么意思|\bexplain\b', re.I)),
)


def _subjects(text):
    for match in LATIN_NAME.finditer(text):
        word = match.group()
        if 2 <= len(word) <= 22 and word.casefold() not in COMMON_NAMES:
            if word.isupper() or word.casefold() in SOFTWARE or re.search(r'[a-z][A-Z]', word):
                yield word
    for match in QUOTED_NAME.finditer(text):
        word = next(group.strip() for group in match.groups() if group is not None)
        if CJK.search(word) and not GENERIC_PHRASE.search(word) and not re.search(r'[，。！？?\n]', word):
            yield word


def _named_threads(threads):
    if len(threads) < 3:
        return None
    subjects = defaultdict(dict)
    for thread, rows in threads.items():
        for index, message in rows:
            prose = redact_sensitive_text(_user_prose(message.content))
            for name in _subjects(prose):
                subjects[name.casefold()].setdefault(thread, Hit(index, message, '', name))
    groups = [matches for matches in subjects.values() if 2 <= len(matches) < len(threads)
              and len({hit.message.content.strip().casefold() for hit in matches.values()}) >= 2]
    groups.sort(key=len, reverse=True)
    if not groups:
        return None
    first = groups[0]
    # Two names that appear together in the exact same conversations are one thread
    # of evidence. Choose a second subject only if both have their own contexts.
    second = next((group for group in groups[1:] if len(group.keys() - first.keys()) >= 2 and first.keys() - group.keys()), None)
    examples, clauses, names = [], [], []
    for matches in ([first, second] if second else [first]):
        hits = list(matches.values())
        name = hits[0].cue
        names.append(name)
        witnesses = [hits[0], next(hit for hit in hits[1:] if hit.message.content.strip().casefold() != hits[0].message.content.strip().casefold())]
        examples.extend(witnesses)
        actions = [label for label, pattern in TASK_WORDS if any(pattern.search(_user_prose(hit.evidence()['text'])) for hit in witnesses)]
        phrase = f'{len(hits)} 段不同的会话都提到了「{name}」'
        if actions:
            phrase += '，其中谈到' + '和'.join(actions[:2])
        clauses.append(phrase + '。')
    caveat = '只统计明确用户发言里实际出现的词，每段会话只算一次。相同名称可能属于不同项目，无法据此判断任务顺序或完成情况。'
    if second:
        headline = f'{names[0]} 和 {names[1]}，两个反复遇到的题目'
        return _card(headline, ''.join(clauses) + '把分散在各个窗口里的问题放回同一题目下，才看得出哪些内容值得一起重读。',
                     len(first.keys() | second.keys()), len(threads), '段会话提到其中一个题目', examples, caveat)
    return _card(f'{names[0]}，你在不同窗口都问到过', clauses[0] + '把这几段放在一起，就得到了一条可以单独回看的主题线。',
                 len(first), len(threads), '段会话提到同一题目', examples, caveat)


def conversation_portrait(messages):
    threads = eligible_threads(messages)
    total = len(threads)
    if total < 2:
        return None
    shift = _topic_shift(threads)
    if shift:
        return shift
    ranked = sorted(requirements(threads).items(), key=lambda item: len(item[1]), reverse=True)
    if ranked:
        criterion, matches = ranked[0]
        first = next(iter(matches.values()))
        if len(matches) >= 2:
            others = list(matches.values())[1:]
            second = max(others, key=lambda hit: (hit.description != first.description, hit.message.title != first.message.title))
            examples = [first, second]
            body = _grounded_pair(first, second) + criterion.implication
            # A competing concern from another thread tells the reader where this explanation ends.
            contrast = next(((other, hit) for other, cases in ranked[1:]
                             for thread, hit in cases.items() if thread not in matches), None)
            if contrast:
                other, hit = contrast
                body += f'另有一段更值得从「{other.name}」来读，{hit.description}。'
                examples.append(hit)
            return _card(criterion.headline, body, len(matches), total, f'段会话提到{criterion.name}', examples,
                         '每段会话按明确用户发言中的措辞计一次。这里能看到提出的要求，实际采用和执行结果仍需后续记录。')
        for other, cases in ranked[1:]:
            other_hit = next((hit for thread, hit in cases.items() if thread not in matches), None)
            if other_hit:
                headline, interpretation = CONTRASTS[frozenset((criterion.name, other.name))]
                return _card(headline, _grounded_pair(first, other_hit) + interpretation,
                             2, total, '段会话形成对照', [first, other_hit], '两个场景各有一例，只能做对照，还不足以认定长期偏好。')
    named = _named_threads(threads)
    if named:
        return named
    # An archive of short unrelated questions often tells us more about depth distribution
    # than about taste. Select the most pronounced split; skip indistinguishable samples.
    deepest = max(threads.values(), key=len)
    singletons = [rows[0] for rows in threads.values() if len(rows) == 1]
    if len(deepest) >= 3 and singletons:
        examples = [Hit(i, m, '', '') for i, m in (deepest[0], deepest[-1], singletons[0])]
        count = sum(map(len, threads.values()))
        label = _context(examples[0], '在最长的一段会话里')
        return _card('有的问题一问即止，有的值得来回推敲',
                     f'这批记录里，{len(singletons)} 段会话只留下一个问题。{label}，你留下了 {len(deepest)} 条发言，占全部 {count} 条明确用户发言的 {len(deepest)/count:.0%}。用总条数来看，会掩盖这种投入的差别。',
                     len(singletons), total, '段会话只留下一问', examples, '会话长短按已导入的用户发言数计算，未载入的追问也许仍在原平台。')
    return None

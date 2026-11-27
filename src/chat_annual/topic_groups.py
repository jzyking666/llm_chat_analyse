"""Small deterministic TF-IDF grouping. Lexical similarity, not semantic embeddings."""
import math
import re
from collections import Counter, defaultdict

STOP = {'the','and','for','with','this','that','you','your','can','how','please','help',
        'what','from','have','will','are','about','一下','这个','什么','怎么','可以','帮我','请问','一个','如何','然后','需要'}


def tokens(text):
    text = re.sub(r'https?://\S+', ' ', text.lower())
    words = re.findall(r'[a-z][a-z0-9_+]{2,}', text)
    for seq in re.findall(r'[\u4e00-\u9fff]{2,}', text):
        words.extend(seq[i:i+2] for i in range(len(seq)-1))
    return [w for w in words if w not in STOP]


def group_conversations(messages, limit=12):
    docs, titles = {}, {}
    for m in messages:
        if m.role != 'user':
            continue
        key = (m.platform, m.conversation_id)
        docs.setdefault(key, '')
        # Limit the feature extraction window, never the general usage statistics.
        if len(docs[key]) < 8000:
            docs[key] += ('\n' + m.content)[:8000-len(docs[key])]
        titles[key] = m.title or m.conversation_id
    counts = {key: Counter(tokens(text)) for key, text in docs.items()}
    frequency = Counter(term for count in counts.values() for term in count)
    vectors = {}
    for key, count in counts.items():
        weights = {term: (1+math.log(n))*math.log(1+len(docs)/(1+frequency[term])) for term, n in count.most_common(100)}
        norm = math.sqrt(sum(v*v for v in weights.values()))
        vectors[key] = {term:v/norm for term,v in weights.items()} if norm else {}
    clusters, posting = [], defaultdict(set)
    for key, vector in vectors.items():
        if not vector:
            continue
        candidates = set()
        for term in sorted(vector, key=vector.get, reverse=True)[:12]:
            candidates.update(posting[term])
        best, score = None, 0.35
        for index in sorted(candidates)[:256]:
            candidate = clusters[index]['vector']
            value = sum(weight*candidate.get(term,0) for term,weight in vector.items())
            if value > score:
                best, score = index, value
        if best is None:
            best = len(clusters)
            clusters.append({'members':[], 'vector':vector.copy(), 'terms':Counter()})
        cluster = clusters[best]
        cluster['members'].append(key)
        cluster['terms'].update(counts[key])
        # Representative vector remains fixed, preventing topic drift through unrelated bridges.
        for term in sorted(cluster['vector'], key=cluster['vector'].get, reverse=True)[:12]:
            posting[term].add(best)
    clusters.sort(key=lambda c: -len(c['members']))
    return [{
        'keywords': [term for term,_ in cluster['terms'].most_common(6)],
        'conversations': len(cluster['members']),
        'examples': [{'platform':key[0],'conversation_id':key[1],'title':titles[key]} for key in cluster['members'][:5]],
    } for cluster in clusters[:limit]]

"""Mechanical evidence checks and optional human-authored benchmark assertions.

These metrics measure specific checks, not overall analyst quality or truth.
"""
from .llm import redact_sensitive_text


def audit_evidence(messages, insights):
    ledger=insights.get('evidence_ledger',[])
    index=insights.get('evidence_index',{})
    checks=valid=0; issues=[]
    if insights.get('coverage', {}).get('mode') == 'ai':
        ledger = [{'evidence':[{'ref':e.get('ref'), 'quote':e.get('text'), 'role':'user'}
                               for e in f.get('evidence',[])]} for f in insights.get('editorial',{}).get('findings',[])]
    for fact in ledger:
        for citation in fact.get('evidence',[]):
            checks+=1; ref=citation.get('ref','')
            if not isinstance(ref,str) or not ref.startswith('m') or not ref[1:].isdigit():
                issues.append({'ref':str(ref),'reason':'invalid_ref'}); continue
            offset=int(ref[1:])-1
            if not 0<=offset<len(messages):
                issues.append({'ref':ref,'reason':'out_of_range'}); continue
            message=messages[offset]
            expected=index.get(ref,{})
            quote=citation.get('quote')
            if expected.get('message_id') != message.id or expected.get('conversation_id') != message.conversation_id or expected.get('platform') != message.platform:
                issues.append({'ref':ref,'reason':'snapshot_identity_mismatch'}); continue
            if not isinstance(quote,str) or len(quote)<4 or quote not in redact_sensitive_text(message.content):
                issues.append({'ref':ref,'reason':'quote_not_found'}); continue
            if citation.get('role') != message.role:
                issues.append({'ref':ref,'reason':'speaker_mismatch'}); continue
            valid+=1
    return {'quote_checks':checks,'valid_quotes':valid,'invalid_quotes':checks-valid,'issues':issues,
            'scope':'仅校验引文、来源标识和角色；不能证明解释或现实事件为真。'}


def evaluate_report(report, messages=None, gold=None):
    insights=report.get('insights',{})
    sections=insights.get('professional_sections',[])
    findings=[f for section in sections for f in section.get('findings',[])]
    text='\n'.join(f.get('statement','') for f in findings)
    ledger={f['id']:f for f in insights.get('evidence_ledger',[]) if isinstance(f,dict) and f.get('id')}
    invalid_links=sum(not f.get('fact_ids') or any(i not in ledger or not ledger[i].get('evidence') for i in f.get('fact_ids',[])) for f in findings)
    invalid_review=0
    for section in sections:
        decisions=[d for log in insights.get('review_log',[]) if log.get('dimension')==section.get('dimension') for d in log.get('decisions',[])]
        for finding in section.get('findings',[]):
            matching=[d for d in decisions if d.get('finding_id')==finding.get('id')]
            if len(matching)!=1 or matching[0].get('verdict')!='supported': invalid_review+=1
    result={'findings_without_unique_supporting_review':invalid_review,'findings':len(findings),'findings_with_invalid_fact_links':invalid_links,
            'dimensions_with_findings':sum(bool(s.get('findings')) for s in sections),
            'semantic_review':'模型辅助复核，需要人工抽查；此处不生成专业水平总分。'}
    if insights.get('coverage',{}).get('mode') == 'ai':
        findings = insights.get('editorial',{}).get('findings',[])
        text = '\n'.join(f['body'] for f in findings)
        invalid_links = sum(not f.get('evidence') or any(e.get('ref') not in insights.get('evidence_index',{})
                            for e in f['evidence']) for f in findings)
        result = {'findings':len(findings), 'dimensions_with_findings':len({f.get('lens') for f in findings}),
                  'findings_with_invalid_fact_links':invalid_links, 'semantic_review':'仅本地引文校验；模型解读需要读者判断。'}
    if messages is not None:
        result['evidence']=audit_evidence(messages,insights)
    assertions=[]
    if gold:
        for item in gold.get('required_substrings',[]):
            assertions.append({'kind':'required','text':item,'passed':item in text})
        for item in gold.get('forbidden_substrings',[]):
            assertions.append({'kind':'forbidden','text':item,'passed':item not in text})
        if 'minimum_dimensions' in gold:
            assertions.append({'kind':'minimum_dimensions','passed':result['dimensions_with_findings']>=gold['minimum_dimensions']})
    result['benchmark_assertions']=assertions
    result['checks_passed']=bool(findings) and invalid_links==0 and invalid_review==0 and all(a['passed'] for a in assertions) and not result.get('evidence',{}).get('invalid_quotes',0)
    result['note']='通过只表示当前可计算断言成立；不代表超过专业分析师，也不保证未检查的结论正确。'
    return result

"""Shared report pipeline for CLI and local web UI."""
from .analyzer import AnalysisOptions, analyze_messages
from .deep_analysis import generate_full_insights, full_analysis_plan
from .llm import generate_llm_insights, LlmConfig
from .local_insights import local_insights
from .models import parse_datetime
from .professional import generate_professional_insights


def select_messages(messages, year=None):
    return [m for m in messages if year is None or
            (parse_datetime(m.created_at) and parse_datetime(m.created_at).year == year)]


def build_report(messages, *, year=None, mode='local', config=None,
                 max_messages=80, max_chars=12000, max_requests=80, language='zh', progress=None, cache=None, check_cancel=None, review_config=None):
    selected = select_messages(messages, year)
    if not selected:
        raise ValueError('所选范围没有消息。请检查导入文件、年份和消息时间。')
    analysis = analyze_messages(selected, AnalysisOptions(year=year))
    if mode == 'local':
        insights = local_insights(analysis)
        from .annual_recap import annual_recap
        recap=annual_recap(selected,analysis)
        insights['annual_recap']=recap
        insights['evidence_refs']=recap['evidence_refs']
        insights['persona']={'name':'你的提问方式','description':recap['signature']}
        insights['themes']=recap['themes']
        insights['recommendations']=recap['actions']
        insights['surprising_patterns']=recap['shifts'] or [
            f"{len(recap['revisited'])} 段代表会话在不同日期被再次回访。",recap['limits']]
    elif mode == 'ai':
        from .ai_recap import generate
        insights = generate(analysis, selected, config or LlmConfig.from_env(), max_chars=max_chars,
                            max_requests=max_requests, language=language, progress=progress, cache=cache, check_cancel=check_cancel)
    elif mode == 'professional':
        insights = generate_professional_insights(analysis, selected, config or LlmConfig.from_env(),
            max_chars=max_chars, max_requests=max_requests, language=language, progress=progress, cache=cache, check_cancel=check_cancel, review_config=review_config)
    elif mode == 'full':
        insights = generate_full_insights(analysis, selected, config or LlmConfig.from_env(),
                                         max_chars=max_chars, max_requests=max_requests,
                                         language=language, progress=progress, cache=cache, check_cancel=check_cancel)
    elif mode in {'aggregate', 'sample'}:
        if max_messages <= 0 or max_chars <= 0:
            raise ValueError('采样消息数和字符数必须为正数')
        insights = generate_llm_insights(analysis, selected, include_content=mode == 'sample', config=config,
                                        max_messages=max_messages, max_chars=max_chars, language=language)
    else:
        raise ValueError(f'Unknown analysis mode: {mode}')
    from .story_engine import assemble_editorial
    insights=assemble_editorial(selected,analysis,insights,mode)
    if insights.get('evidence_refs'):
        refs = set(insights.get('evidence_refs', []))
        insights['evidence_index'] = {
            f'm{i + 1}': {'platform': m.platform, 'conversation_id': m.conversation_id,
                          'message_id': m.id, 'created_at': m.created_at, 'source_path': m.source_path}
            for i, m in enumerate(selected) if f'm{i + 1}' in refs}
    if mode == 'professional':
        from .evaluation import audit_evidence
        insights['quality_checks']['source_audit'] = audit_evidence(selected, insights)
    return analysis, insights

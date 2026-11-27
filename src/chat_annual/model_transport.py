"""Text-only native model API adapters; keys stay in headers, never in URLs."""
from urllib.parse import quote


def build_model_request(config, payload):
    config.require_ready()
    base=config.base_url.rstrip('/')
    headers={'Content-Type':'application/json'}
    if config.api_format=='openai':
        if config.api_key: headers['Authorization']='Bearer '+config.api_key
        return base+'/chat/completions',headers,payload
    system='\n'.join(m['content'] for m in payload['messages'] if m['role']=='system')
    messages=[m for m in payload['messages'] if m['role']!='system']
    if config.api_format=='anthropic':
        if config.api_key: headers['Authorization']='Bearer '+config.api_key
        headers['anthropic-version']=config.api_version
        if config.workspace_id: headers['anthropic-workspace-id']=config.workspace_id
        body={'model':payload['model'],'system':system,'messages':messages,'max_tokens':config.max_output_tokens}
        return base+'/messages',headers,body
    if config.api_format=='gemini':
        if config.api_key: headers['x-goog-api-key']=config.api_key
        model=payload['model'].removeprefix('models/')
        body={'systemInstruction':{'parts':[{'text':system}]},
              'contents':[{'role':'model' if m['role']=='assistant' else 'user','parts':[{'text':m['content']}]} for m in messages],
              'generationConfig':{'temperature':payload.get('temperature',0.2),'responseMimeType':'application/json',
                                  'maxOutputTokens':config.max_output_tokens}}
        return base+'/models/'+quote(model,safe='-_.')+':generateContent',headers,body
    raise ValueError('Unsupported model API format')


def normalize_model_response(config, data):
    if not isinstance(data,dict): raise RuntimeError('模型响应不是 JSON 对象')
    if config.api_format=='openai':
        if any(c.get('finish_reason') in {'length','content_filter'} for c in data.get('choices',[]) if isinstance(c,dict)):
            raise RuntimeError('模型输出被截断或过滤，未将部分结果当作成功分析。')
        return data
    if config.api_format=='anthropic':
        if data.get('stop_reason')=='max_tokens': raise RuntimeError('模型输出被截断，请提高最大输出 token 后重试。')
        blocks=data.get('content',[])
        text='\n'.join(b['text'] for b in blocks if isinstance(b,dict) and b.get('type')=='text' and isinstance(b.get('text'),str)) if isinstance(blocks,list) else ''
    else:
        candidates=data.get('candidates',[])
        if not isinstance(candidates,list) or not candidates: raise RuntimeError('Gemini 未返回候选正文，可能是内容限制或模型不兼容。')
        candidate=candidates[0]
        if candidate.get('finishReason')=='MAX_TOKENS': raise RuntimeError('模型输出被截断，请提高最大输出 token 后重试。')
        parts=candidate.get('content',{}).get('parts',[])
        text='\n'.join(p['text'] for p in parts if isinstance(p,dict) and not p.get('thought') and isinstance(p.get('text'),str))
    if not text.strip(): raise RuntimeError('模型没有返回可用于分析的文本正文')
    return {'choices':[{'message':{'content':text}}]}

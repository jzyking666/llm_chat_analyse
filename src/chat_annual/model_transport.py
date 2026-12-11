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


class IncompleteModelOutput(RuntimeError):
    def __init__(self, message, usage):
        super().__init__(message)
        self.usage = usage


def model_usage(config, data):
    if config.api_format == 'openai':
        return data.get('usage') or {}
    if config.api_format == 'anthropic' and isinstance(data.get('usage'), dict):
        usage = data['usage']
        if 'input_tokens' in usage:
            return {'prompt_tokens':sum(usage.get(k, 0) for k in
                ('input_tokens','cache_read_input_tokens','cache_creation_input_tokens')),
                'completion_tokens':usage.get('output_tokens')}
    if config.api_format == 'gemini' and isinstance(data.get('usageMetadata'), dict):
        usage = data['usageMetadata']
        return {'prompt_tokens':usage.get('promptTokenCount'),
                               'completion_tokens':usage.get('candidatesTokenCount', 0) + usage.get('thoughtsTokenCount', 0)
                               if 'candidatesTokenCount' in usage else None}
    return {}


def normalize_model_response(config, data):
    if not isinstance(data,dict): raise RuntimeError('模型响应不是 JSON 对象')
    if config.api_format=='openai':
        if any(c.get('finish_reason') in {'length','content_filter'} for c in data.get('choices',[]) if isinstance(c,dict)):
            raise IncompleteModelOutput('模型输出被截断或过滤。', model_usage(config, data))
        return data
    if config.api_format=='anthropic':
        if data.get('stop_reason')=='max_tokens': raise IncompleteModelOutput('模型输出达到 token 上限，正文被截断。', model_usage(config, data))
        blocks=data.get('content',[])
        text='\n'.join(b['text'] for b in blocks if isinstance(b,dict) and b.get('type')=='text' and isinstance(b.get('text'),str)) if isinstance(blocks,list) else ''
    else:
        candidates=data.get('candidates',[])
        if not isinstance(candidates,list) or not candidates: raise RuntimeError('Gemini 未返回候选正文，可能是内容限制或模型不兼容。')
        candidate=candidates[0]
        if candidate.get('finishReason')=='MAX_TOKENS': raise IncompleteModelOutput('模型输出达到 token 上限，正文被截断。', model_usage(config, data))
        parts=candidate.get('content',{}).get('parts',[])
        text='\n'.join(p['text'] for p in parts if isinstance(p,dict) and not p.get('thought') and isinstance(p.get('text'),str))
    if not text.strip(): raise RuntimeError('模型没有返回可用于分析的文本正文')
    result = {'choices':[{'message':{'content':text}}]}
    usage = model_usage(config, data)
    if usage:
        result['usage'] = usage
    return result

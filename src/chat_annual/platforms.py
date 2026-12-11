"""Capability catalogue, not a promise that every website exposes a history API."""
from dataclasses import dataclass, asdict
import sys
from .site_reader import SITES
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Platform:
    id: str
    name: str
    domains: tuple[str, ...] = ()
    native_import: str | None = None
    credential_sync: bool = False
    guide: str | None = None
    notes: str = '可导入标准 JSON / Markdown / CSV；浏览器捕获仅覆盖实际提取的消息。'


PLATFORMS = [
    Platform('chatgpt','ChatGPT',('chatgpt.com','chat.openai.com'),'chatgpt-export',True,
             'https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data', '官方导出优先；网页 token 同步为实验性，不能保证项目和归档历史完整。'),
    Platform('claude','Claude',('claude.ai',),'claude-export',False,
             'https://support.claude.com/en/articles/9450526-export-your-claude-data', '支持导出和已捕获的历史响应；尚无直接凭据同步。'),
    Platform('gemini','Gemini / Bard',('gemini.google.com','bard.google.com'),'gemini-takeout',False,
             'https://support.google.com/gemini/answer/16920332', '支持 Takeout 活动 JSON 的明确请求 / 回答字段；缺少回答时会标记，不能补造。'),
    Platform('deepseek','DeepSeek',('chat.deepseek.com',),'deepseek-export',True),
    Platform('doubao','豆包',('www.doubao.com','doubao.com'),None,True),
    Platform('copilot','Microsoft Copilot',('copilot.microsoft.com',)),
    Platform('grok','Grok',('grok.com',)),
    Platform('perplexity','Perplexity',('www.perplexity.ai','perplexity.ai')),
    Platform('poe','Poe',('poe.com',)),
    Platform('kimi','Kimi',('www.kimi.com','kimi.com','kimi.moonshot.cn')),
    Platform('qwen','通义 / Qwen',('chat.qwen.ai','www.qianwen.com','tongyi.aliyun.com')),
    Platform('glm','智谱清言 / GLM',('chatglm.cn','chat.z.ai')),
    Platform('yuanbao','腾讯元宝',('yuanbao.tencent.com',)),
    Platform('wenxin','文小言 / 文心一言',('wenxin.baidu.com','chat.baidu.com','yiyan.baidu.com','wenxiaoyan.com')),
    Platform('spark','讯飞星火',('xinghuo.xfyun.cn',)),
    Platform('minimax','MiniMax / 海螺',('chat.minimax.io','hailuoai.com')),
    Platform('mistral','Mistral Le Chat',('chat.mistral.ai',)),
    Platform('huggingchat','HuggingChat',('huggingface.co',)),
    Platform('meta','Meta AI',('www.meta.ai','meta.ai')),
    Platform('notebooklm','NotebookLM',('notebooklm.google.com',)),
    Platform('you','You.com',('you.com',)),
    Platform('phind','Phind',('www.phind.com',)),
    Platform('openwebui','Open WebUI',(), 'workspace-export',False,
             'https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/', '支持含 chat.history.messages 的 JSON 和 NDJSON 导出。'),
    Platform('librechat','LibreChat',(), 'workspace-export',False,
             'https://www.librechat.ai/docs/features/import_convos', '支持顺序或递归 messages JSON 导出。'),
    Platform('lobechat','LobeChat'), Platform('cherry-studio','Cherry Studio'),
    Platform('chatbox','Chatbox'), Platform('sillytavern','SillyTavern'),
    Platform('ollama','Ollama / 本机助手'), Platform('lmstudio','LM Studio'),
    Platform('cursor','Cursor'), Platform('cline','Cline / Roo Code'),
    Platform('codex','Codex / 编程代理'), Platform('custom','其他平台 / 自定义'),
]


def platform_catalog():
    return [{**asdict(p), 'login_url':SITES[p.id][0] if p.id in SITES else None,
             'preferred_method': 'safari' if sys.platform == 'darwin' and p.id in {'gemini', 'chatgpt'} else 'browser',
             'manual_safari': sys.platform == 'darwin' and p.id == 'glm',
             'connection_methods': (['browser'] if p.id in SITES or p.credential_sync else [])
                                  + (['credential'] if p.credential_sync else [])
                                  + (['safari'] if p.id in {'chatgpt','gemini'} and sys.platform=='darwin' else []),
             'browser_capture': '用户触发的当前页 DOM 捕获；选择器需核对',
             'universal_import': ['generic-json','markdown','csv','mapped-json']}
            for p in PLATFORMS]


def platform_for_url(url):
    host = (urlsplit(url).hostname or '').lower()
    for p in PLATFORMS:
        if host in p.domains:
            return p.id
    return 'custom'

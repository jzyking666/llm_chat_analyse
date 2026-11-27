import json
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from .base import Connector
from ..models import Conversation, stable_id


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in {'script','style'}: self.skip+=1
        if tag in {'br','p','div','li','pre'}: self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in {'script','style'}: self.skip=max(0,self.skip-1)
    def handle_data(self, value):
        if not self.skip: self.parts.append(value)


def clean_html(value):
    if isinstance(value, dict): value=value.get('html','')
    if not isinstance(value, str): return ''
    parser=TextOnly(); parser.feed(value)
    return ''.join(parser.parts).strip()


def is_gemini(item):
    return isinstance(item, dict) and ('gemini.google.com' in str(item.get('titleUrl','')) or
        'gemini' in str(item.get('header','')).lower() or str(item.get('header','')).lower() == 'bard' or
        any('gemini' in str(x).lower() or 'bard' == str(x).lower() for x in item.get('products',[])))


class GeminiTakeoutConnector(Connector):
    name='gemini-takeout'
    description='Gemini/Bard Takeout activity JSON; missing responses explicitly marked.'
    suffixes={'.json'}

    def can_handle(self,path):
        if not super().can_handle(path): return False
        try:
            data=json.loads(path.read_text(encoding='utf-8-sig'))
            return isinstance(data,list) and any(is_gemini(i) for i in data)
        except (OSError,ValueError): return False

    def import_path(self,path):
        data=json.loads(path.read_text(encoding='utf-8-sig')); groups={}
        for index,item in enumerate(data):
            if not is_gemini(item): continue
            url=item.get('titleUrl',''); match=re.search(r'/app/(?:c/)?([^/]+)',urlsplit(url).path)
            cid=match.group(1) if match else stable_id('gemini-activity',item.get('time'),index)
            groups.setdefault(cid,Conversation(id=cid,platform='gemini',title='Gemini 活动记录',source_path=str(path)))
            conv=groups[cid]; request=response=''
            for detail in item.get('details',[]):
                name=str(detail.get('name','')).lower()
                if name in {'request','prompt','user'}: request=detail.get('value','')
                if name in {'response','answer','assistant'}: response=detail.get('value','')
            title=item.get('title','')
            if not request and re.match(r'^(Prompted|Asked)\s+',title,re.I):
                request=re.sub(r'^(Prompted|Asked)\s+','',title,flags=re.I)
            response=response or clean_html(item.get('safeHtmlItem',''))
            if not request and not response:
                raise ValueError('Gemini 活动项没有可明确识别的正文，未将活动标题伪装成聊天内容；请使用浏览器捕获或字段映射')
            scope='gemini-activity-with-response' if response else 'gemini-activity-response-missing'
            if request: conv.add_message('user',request,created_at=item.get('time'),metadata={'sync_scope':scope})
            if response: conv.add_message('assistant',response,created_at=item.get('time'),metadata={'sync_scope':scope})
        return list(groups.values())

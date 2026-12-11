"""Ephemeral account connections: enumerate metadata first, read only selected conversations."""
import copy
import secrets
import threading
import time

from .browser_login import open_browser_session, LOGIN_URLS
from .site_reader import open_website, SITES, WaitingForHistory, WaitingForVerification
from .sync import SyncOptions, sync_history
from .sync.transport import HistoryTransport


class AccountConnections:
    def __init__(self, lifetime=7200):
        self.lifetime=lifetime
        self.lock=threading.RLock()
        self.connections={}

    def _prune(self):
        for cid in list(self.connections):
            if self.connections[cid]['expires']<time.monotonic():
                self.disconnect(cid)

    def connect(self,provider,credential='',query=None,method='credential'):
        website = method in {'safari','website'} or (method=='browser' and provider in SITES and provider not in LOGIN_URLS)
        if provider not in (SITES if website else LOGIN_URLS):
            raise ValueError('该平台目前支持文件导入；尚无账号连接适配器')
        if not isinstance(credential,str): raise ValueError('登录凭据应为文本')
        if query is not None and not isinstance(query,dict): raise ValueError('连接参数应为 JSON 对象')
        if method not in {'credential','browser','website','safari'}:
            raise ValueError('Unknown connection method')
        if method=='credential':
            HistoryTransport(provider,credential,query=query) # Validate without a network request.
        with self.lock:
            self._prune()
            if len(self.connections)>=4:
                raise ValueError('请先断开不再使用的账号连接')
            cid=secrets.token_hex(16)
            self.connections[cid]={'id':cid,'provider':provider,'state':'connecting',
                'message':'正在连接并读取会话列表…','credential':credential,'query':query,
                'sessions':[],'listing_complete':False,'warnings':[],'transport':None,'method':method,'expires':time.monotonic()+self.lifetime,'requests':0,'page_reader':website}
            expiry=threading.Timer(self.lifetime,self.disconnect,args=(cid,))
            expiry.daemon=True
            self.connections[cid]['expiry_timer']=expiry
            expiry.start()
        if website:
            def open_window():
                try:
                    reader=open_website(provider,method)
                    with self.lock:
                        if cid not in self.connections:
                            reader.close()
                            return
                        self.connections[cid].update(transport=reader,state='connecting' if method=='browser' else 'awaiting_login',
                            message='请在新窗口完成官网登录，展开历史侧栏，然后回到这里点击“读取会话列表”。')
                    if method=='browser':
                        self._start_listing(cid,automatic=True)
                except Exception as exc:
                    with self.lock:
                        if cid in self.connections:
                            self.connections[cid].update(state='failed',message=str(exc) if isinstance(exc,(ValueError,RuntimeError)) else '官网窗口打开失败。')
            threading.Thread(target=open_window,daemon=True).start()
        else:
            self._start_listing(cid)
        return self.status(cid)

    def retry(self,cid):
        with self.lock:
            state=self.status(cid)
            if not state['can_retry']:raise ValueError('登录窗口已不可用，请重新连接账号')
            self.connections[cid].update(state='connecting',message='正在使用已登录的窗口重新读取会话列表…',requests=0)
        self._start_listing(cid)
        return self.status(cid)

    def _start_listing(self,cid,automatic=False):
        with self.lock:
            item=self.connections[cid]
            provider,credential,query,method=(item[k] for k in ('provider','credential','query','method'))
            existing_transport=item.get('transport')
        def check():
            with self.lock:
                if cid not in self.connections or self.connections[cid]['expires']<time.monotonic():
                    raise RuntimeError('连接已断开或过期')
        def update(**values):
            with self.lock:
                if cid in self.connections: self.connections[cid].update(values)
        def work():
            current_credential=credential
            transport=existing_transport
            try:
                current_query=query
                if method=='browser' and not item['page_reader'] and transport is None:
                    transport=open_browser_session(provider,check_cancel=check,
                        progress=lambda message:update(message=message))
                    try:check()
                    except Exception:
                        transport.close();raise
                    update(transport=transport,message='已识别登录，正在通过该浏览器读取会话列表…')
                if item['page_reader']:
                    if automatic:
                        deadline=time.monotonic()+300
                        while True:
                            check()
                            try:
                                sessions,summary=transport.list(automatic=True)
                                break
                            except WaitingForVerification:
                                raise
                            except WaitingForHistory as exc:
                                if time.monotonic()>=deadline:
                                    raise
                                update(message=str(exc)+' 工作台正在等待官网加载。')
                                transport.stopped.wait(1.2)
                    else:
                        sessions,summary=transport.list()
                else:
                    sessions,summary=sync_history(provider,current_credential,query=current_query,list_only=True,
                        transport=transport,check_cancel=check,progress=lambda n,total:update(requests=n))
                check()
                # Never retain raw provider envelopes or arbitrary profile fields.
                cleaned=[{'id':str(s['id']),'title':str(s.get('title') or s.get('name') or '未命名会话')[:300],
                          'updated_at':s.get('updated_at') or s.get('update_time'),
                          'created_at':s.get('created_at') or s.get('create_time')} for s in sessions]
                warnings=summary.get('warnings',[])
                update(sessions=cleaned,state='ready',listing_complete=summary.get('pagination_complete',False),warnings=warnings,
                    message=f'已连接，找到 {len(cleaned)} 段会话。请勾选需要分析的记录。'+(' '+ ' '.join(warnings) if warnings else ''))
            except WaitingForVerification as exc:
                update(state='awaiting_verification', sessions=[], message=str(exc) + ' 完成后点击「重新读取列表」。')
            except Exception as exc:
                message=str(exc) if isinstance(exc,(RuntimeError,ValueError)) else '账号连接失败，请重新登录后重试。'
                if current_credential: message=message.replace(current_credential,'[credential]')
                # A history failure must not destroy a successful official login.
                # Keep the live browser until explicit disconnect or expiration.
                retained=transport if method in {'browser','website','safari'} and transport is not None and not transport.stopped.is_set() else None
                update(state='failed',message=message[:800],credential='',query=None,transport=retained)
        threading.Thread(target=work,daemon=True,name='account-connect-'+cid).start()

    def status(self,cid):
        with self.lock:
            self._prune()
            if cid not in self.connections: raise ValueError('连接已过期，请重新连接账号')
            item=self.connections[cid]
            transport=item.get('transport')
            if transport is not None and transport.stopped.is_set() and item['state']=='ready':
                item.update(state='failed',message='登录窗口已关闭或连接中断，请重新连接账号。',transport=None)
            result=copy.deepcopy({k:item[k] for k in ('id','provider','method','state','message','sessions','requests','listing_complete','warnings')})
            retryable=item['state']=='failed' or (item['page_reader'] and item['state'] in {'awaiting_login','awaiting_verification','ready'})
            result['can_retry']=retryable and transport is not None and not transport.stopped.is_set()
            return result

    def selected(self,cid,ids):
        if not isinstance(ids,list) or not ids or any(not isinstance(i,str) for i in ids):
            raise ValueError('请至少选择一段会话')
        with self.lock:
            self.status(cid)
            item=self.connections[cid]
            if item['state']!='ready': raise ValueError('账号连接尚未就绪')
            requested=set(ids)
            available={s['id']:s for s in item['sessions']}
            if not requested.issubset(available): raise ValueError('所选会话不属于当前连接')
            return {'provider':item['provider'],'credential':item['credential'],'query':copy.deepcopy(item['query']),
                    'transport':item.get('transport'),
                    'listing_complete':item['listing_complete'],'visible_only':item['page_reader'],
                    'sessions':[copy.deepcopy(s) for s in item['sessions'] if s['id'] in requested]}

    def disconnect(self,cid):
        with self.lock:
            item=self.connections.pop(cid,None)
            if item:
                item['expiry_timer'].cancel()
                if item.get('transport') is not None:item['transport'].close()
        return {'disconnected':True}

    def close(self):
        with self.lock:
            for cid in list(self.connections): self.disconnect(cid)

'use strict';
const $=id=>document.getElementById(id);let archive;
const sites={
 'chatgpt.com':['chatgpt','[data-message-author-role="user"]','[data-message-author-role="assistant"]'],
 'chat.openai.com':['chatgpt','[data-message-author-role="user"]','[data-message-author-role="assistant"]'],
 'claude.ai':['claude','[data-testid="user-message"]','.font-claude-response'],
 'gemini.google.com':['gemini','user-query','model-response'],
 'chat.deepseek.com':['deepseek'], 'www.doubao.com':['doubao'], 'doubao.com':['doubao'],
 'copilot.microsoft.com':['copilot'],'grok.com':['grok'],'www.perplexity.ai':['perplexity'],
 'poe.com':['poe'],'www.kimi.com':['kimi'],'kimi.com':['kimi'],'kimi.moonshot.cn':['kimi'],
 'chat.qwen.ai':['qwen'],'www.qianwen.com':['qwen'],'tongyi.aliyun.com':['qwen'],
 'chatglm.cn':['glm'],'chat.z.ai':['glm'],'yuanbao.tencent.com':['yuanbao'],
 'yiyan.baidu.com':['wenxin'],'xinghuo.xfyun.cn':['spark'],'chat.minimax.io':['minimax'],
 'chat.mistral.ai':['mistral'],'huggingface.co':['huggingchat'],'www.meta.ai':['meta'],
 'notebooklm.google.com':['notebooklm'],'you.com':['you'],'www.phind.com':['phind']
};
async function active(){const tabs=await chrome.tabs.query({active:true,currentWindow:true});if(!tabs[0])throw Error('没有当前标签页');return tabs[0]}
active().then(tab=>{const host=new URL(tab.url).hostname;const site=sites[host]||['custom'];$('platform').value=site[0];$('userSelector').value=site[1]||'[data-message-author-role="user"], [data-role="user"]';$('assistantSelector').value=site[2]||'[data-message-author-role="assistant"], [data-role="assistant"]'}).catch(e=>$('status').textContent=e.message);
$('capture').onclick=async()=>{
 $('capture').disabled=true;$('export').disabled=true;archive=null;
 try{const tab=await active();const results=await chrome.scripting.executeScript({target:{tabId:tab.id},func:collect,args:[$('userSelector').value,$('assistantSelector').value]});const value=results[0].result;if(value.error)throw Error(value.error);if(!value.messages.length)throw Error('未匹配到消息。请核对选择器或使用平台官方导出。');
 archive={conversations:[{id:value.url,title:value.title,platform:$('platform').value.trim()||'custom',messages:value.messages}],capture:{scope:'browser-dom-loaded-messages-only',captured_at:new Date().toISOString()}};
 $('preview').value=archive.conversations[0].messages.map(m=>`${m.role}: ${m.content}`).join('\n\n');$('status').textContent=`已提取 ${value.messages.length} 条消息。请核对预览；这不是账号全量备份。`;$('export').disabled=false;
 }catch(e){$('status').textContent=e.message;$('preview').value=''}finally{$('capture').disabled=false}
};
function collect(userSelector,assistantSelector){
 try{const user=[...document.querySelectorAll(userSelector)],assistant=[...document.querySelectorAll(assistantSelector)];const roles=new Map();for(const n of user)roles.set(n,'user');for(const n of assistant){if(roles.has(n))return{error:'同一个节点同时匹配两种角色，请调整选择器。'};roles.set(n,'assistant')}
 const nodes=[...roles.keys()].filter(n=>n.getClientRects().length&&![...roles.keys()].some(parent=>parent!==n&&parent.contains(n)));
 nodes.sort((a,b)=>a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING?-1:1);
 const date=Date.now();const messages=[];for(const [i,node] of nodes.entries()){const content=(node.innerText||'').trim();if(!content)continue;messages.push({id:node.getAttribute('data-message-id')||node.id||`capture-${date}-${i}`,role:roles.get(node),content,metadata:{sync_scope:'browser-dom-loaded-messages-only',timestamp_origin:'unknown'}})}
 const url=new URL(location.href);return{url:url.origin+url.pathname,title:document.title,messages};
 }catch(e){return{error:'选择器无效或页面不可读取：'+e.message}}
}
$('export').onclick=()=>{if(!archive)return;const url=URL.createObjectURL(new Blob([JSON.stringify(archive,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`chat-annual-${archive.conversations[0].platform}-${Date.now()}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};

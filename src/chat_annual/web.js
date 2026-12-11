'use strict';
const $=id=>document.getElementById(id);
let result, resultJob, resumeJob, submittedJob, busyPolling=false, initializedJobs=false, connectionPolling=false;
const viewed=new Set();
let connectionId=sessionStorage.getItem('chatAnnualConnection'),connectionState=null,selectedIds=new Set(),renderedConnection=null;
function selectionData(){if($('analysisSource').value!=='account')return {};if(connectionState && connectionState.provider!==$('accountProvider').value)throw Error('请先连接当前选择的平台，再勾选会话。');if(!connectionId||connectionState?.state!=='ready')throw Error('请先连接账号并等待会话列表加载');if(!selectedIds.size)throw Error('请至少勾选一段会话');return{connection_id:connectionId,selected_ids:[...selectedIds]}}
async function api(path,data){
  const response=await fetch(path,{method:data===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-Session-Token':sessionToken},...(data===undefined?{}:{body:JSON.stringify(data)})});
  const value=await response.json();if(!response.ok)throw Error(value.error||'请求失败');return value;
}
function status(text,error=false){$('status').textContent=text;$('status').classList.toggle('error',error)}
async function checkRuntime(){try{const runtime=await api('/api/runtime');if(runtime.browser_history_protocol!==5 || runtime.report_reader!==1 || runtime.website_reader!==3 || runtime.bounded_ai!==1)throw Error();$('runtimeStatus').textContent=`服务版本 ${runtime.version}`;return runtime}catch(e){const message='后端服务需要重启：请在启动服务的终端按 Control+C，重新运行启动命令，再刷新本页。';$('runtimeStatus').textContent=message;throw Error(message)}}
async function refresh(){const s=await api('/api/status');$('archive').textContent=`本地档案 · ${s.messages} 条消息`;const year=$('year').value;$('year').replaceChildren(new Option('全部年份',''),...s.years.map(y=>new Option(y,y)));$('year').value=s.years.includes(Number(year))?year:''}
function modeChanged(){
 const ai=$('mode').value==='ai';
 $('reviewerPanel').classList.add('hidden');
 $('consentText').textContent='我同意发送脱敏用户节选、日期及统计数量给所选模型。自动脱敏可能遗漏敏感信息。';
 $('planNote').textContent='最多 1 次模型请求。输入说明与节选合计最多 12,000 字符，输出最多 2,400 token。';
 for(const id of ['llm','full','consentRow']) $(id).classList.toggle('hidden',!ai);
 $('consent').checked=false;
 $('modeNote').textContent=ai?'本地先读完整记录，模型从用户节选中找出跨对话的取舍、变化和仍待验证的问题。相同请求可复用本机结果。':'全部在本机完成，从原话中挑选返场、改稿和常聊的话题。';
 resumeJob=null;
 $('analyze').textContent='生成回顾';
}
$('mode').onchange=modeChanged;
$('year').onchange=modeChanged;
$('syncProvider').onchange=()=>$('doubaoQuery').classList.toggle('hidden',$('syncProvider').value!=='doubao');
async function busy(button,fn){button.disabled=true;try{await fn()}catch(e){status(e.message,true)}finally{button.disabled=false}}
$('import').onclick=()=>busy($('import'),async()=>{
 const files=[...$('files').files];if(!files.length)throw Error('请先选择档案文件');if(files.reduce((sum,f)=>sum+f.size,0)>46*1024*1024)throw Error('文件总大小超过页面上传上限，请分次导入或使用 CLI');status('正在导入和去重…');const payload=[];
 for(const f of files){const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(Error('无法读取文件'));reader.readAsDataURL(f)});payload.push({name:f.name,data:encoded})}
 await api('/api/import',{files:payload,platform:$('platform').value,mapping:$('mapping').value.trim()?JSON.parse($('mapping').value):null});await refresh();$('analysisSource').value='local';sourceChanged();status('导入完成，已切换为本地档案分析。');
});
function syncData(){const credential=$('credential').value.trim();if(!credential)throw Error('请填写自己的网页登录凭据');let query;try{query=JSON.parse($('query').value||'{}')}catch(e){throw Error('设备参数必须是合法 JSON 对象')};return{provider:$('syncProvider').value,credential,query,conversation_ids:$('conversationIds').value.split(',').map(x=>x.trim()).filter(Boolean)}}
$('sync').onclick=()=>busy($('sync'),async()=>{const job=await api('/api/sync',syncData());$('credential').value='';$('query').value='';status('历史同步已在后台开始。');await pollJobs()});
$('plan').onclick=()=>busy($('plan'),async()=>{
 const limit=Math.min(2400,Number($('maxOutput').value));
 if(!(limit>0))throw Error('最大输出 token 必须为正数');
 if($('analysisSource').value==='account'){
   const scope=selectionData();
   $('planNote').textContent=`已选 ${scope.selected_ids.length} 段会话。读取后在本机选取节选，最多请求 1 次，输入最多 12,000 字符，输出上限 ${limit} token。`;
   return;
 }
 const p=await api('/api/plan',{year:$('year').value,mode:'ai',max_output_tokens:limit});
 $('planNote').textContent=`本地统计 ${p.selected_messages} 条消息。模型材料含 ${p.sampled_threads} 段会话的 ${p.messages} 条节选，含说明共 ${p.input_chars} 字符，最多请求 ${p.requests} 次，输出上限 ${p.output_limit} token。`;
});
function analysisData(){if($('mode').value==='local')return {...(resumeJob?{}:selectionData()),mode:'local',year:$('analysisSource').value==='account'?'':$('year').value};return{...(resumeJob?{}:selectionData()),year:$('analysisSource').value==='account'?'':$('year').value,mode:$('mode').value,base_url:$('base_url').value.trim(),model:$('model').value.trim(),api_key:$('api_key').value,consent:$('consent').checked,max_requests:1,api_format:$('apiFormat').value,max_output_tokens:Number($('maxOutput').value),api_version:$('apiVersion').value,workspace_id:$('workspaceId').value.trim(),reviewer:resumeJob&&!$('reviewerPanel').classList.contains('hidden')&&$('reviewEnabled').checked?{base_url:$('reviewBase').value.trim(),model:$('reviewModel').value.trim(),api_key:$('reviewKey').value,api_format:$('reviewFormat').value,api_version:$('reviewVersion').value,workspace_id:$('reviewWorkspace').value.trim()}:null}}
$('analyze').onclick=()=>busy($('analyze'),async()=>{const data=analysisData();if(data.mode==='ai')await checkRuntime();if(resumeJob){delete data.selected_ids;if(connectionId)data.connection_id=connectionId}if(['ai','sample','full','professional'].includes(data.mode)&&!$('consentRow').classList.contains('hidden')&&!data.consent)throw Error('请确认正文发送授权');const job=await api(resumeJob?`/api/jobs/${resumeJob}/resume`:'/api/analysis-jobs',data);$('api_key').value='';$('reviewKey').value='';modeChanged();submittedJob=job.id;status('分析已在后台开始，可以刷新页面，或在任务列表查看进度。');await pollJobs();$('jobsPanel').scrollIntoView({block:'start'})});
function action(label,fn){const b=document.createElement('button');b.className='secondary';b.textContent=label;b.onclick=()=>busy(b,fn);return b}
async function showResult(job){
 const value=await api(`/api/jobs/${job.id}/result`);
 if(value.sync){status(`已同步 ${value.sync.conversations} 段会话、${value.sync.messages} 条消息。\n${value.sync.warnings.join('\n')}`);await refresh();return}
 result=value;resultJob=job.id;const q=result.report.insights.quality_checks;$('qualitySummary').classList.toggle('hidden',!q);$('qualitySummary').textContent=q?`引文校验事实：${q.quoted_facts}；保留结论：${q.retained_findings}；剔除草稿结论：${q.removed_findings}。\n有结论的维度：${q.dimensions_with_findings} / ${q.dimensions_total}。这些检查不等于人工专业认证。`:'';$('readResult').href=readerUrl(job);$('result').classList.remove('hidden');
 const coverage=value.report.insights.coverage;
 if(coverage?.mode==='ai'){
   const usage=coverage.usage||{};
   const tokens=coverage.requests?`输入 ${usage.prompt_tokens??'未返回'} / 输出 ${usage.completion_tokens??'未返回'} token`:(coverage.cache_hits?'已复用本机缓存':'无可用节选');
   $('qualitySummary').textContent=`模型材料覆盖 ${coverage.sampled_threads} 段对话，实际请求 ${coverage.requests} 次。 ${tokens}。${coverage.output_notice||''}`;
   $('qualitySummary').classList.remove('hidden');
 }
 const refs=Object.keys(result.report.insights.evidence_index||{});$('evidenceRef').replaceChildren(...refs.map(r=>new Option(r,r)));$('evidencePanel').classList.toggle('hidden',!refs.length);$('evidenceText').textContent='';status('回顾已生成。证据索引可以回到本地原消息核对。');
}
function readerUrl(job){return '/reports/'+encodeURIComponent(job.id)+'.html'}
function readerLink(job){
 const link=document.createElement('a');
 link.className='read-link';link.href=readerUrl(job);link.textContent='查看报告';
 return link;
}
function selectUnread(job){
 const provider=job.parameters.account_source?.provider;
 if(connectionState?.state!=='ready'||connectionState.provider!==provider||$('accountProvider').value!==provider)
   throw Error('请先重新连接原平台账号，再勾选未读会话。');
 const wanted=new Set(job.account_read.unread.map(row=>row.id));
 const available=connectionState.sessions.filter(row=>wanted.has(row.id));
 if(!available.length)throw Error('当前列表里没有这几段会话。请展开官网历史，重新读取列表后按标题选择。');
 selectedIds=new Set(available.map(row=>row.id));
 $('conversationSearch').value='';
 $('analysisSource').value='account';sourceChanged();renderConversations();
 $('conversationPicker').classList.remove('hidden');$('conversationPicker').scrollIntoView({block:'center'});
 status(`已勾选 ${available.length}/${wanted.size} 段未读会话。可核对范围并生成新的回顾。`);
}
async function pollJobs(){
 if(busyPolling)return;busyPolling=true;
 try{const value=await api('/api/jobs');const nodes=[];const states={queued:'等待',running:'运行中',cancelling:'正在取消',completed:'已完成',failed:'失败',cancelled:'已取消',interrupted:'已中断'};
 for(const job of value.jobs){const row=document.createElement('div');row.className='job';const title=document.createElement('strong');title.textContent=`${job.kind==='sync'?'历史同步':'对话回顾'} · ${states[job.state]||job.state} · ${job.created_at}`;row.append(title);const text=document.createElement('small');text.textContent=job.message;row.append(text);
 if(job.id===submittedJob && ['failed','cancelled','interrupted'].includes(job.state) && !viewed.has(job.id)){viewed.add(job.id);status(job.message,job.state==='failed')}
 if(job.total && ['running','cancelling','queued'].includes(job.state)){const progress=document.createElement('progress');progress.max=job.total;progress.value=job.completed;progress.setAttribute('aria-label','任务进度');row.append(progress)}
 if(['running','queued','cancelling'].includes(job.state)){row.append(action('取消',async()=>{await api(`/api/jobs/${job.id}/cancel`,{});await pollJobs()}))}
 if(job.state==='completed'){
   if(job.kind==='sync') row.append(action('查看同步结果',()=>showResult(job)));
   else row.append(readerLink(job),action('导出与证据',async()=>{await showResult(job);$('result').scrollIntoView()}));
   if(job.account_read?.unread?.length) row.append(action('勾选未读会话',()=>selectUnread(job)));
   if(!viewed.has(job.id)){
     viewed.add(job.id);
     if(initializedJobs && job.kind==='sync') await showResult(job);
     if(job.id===submittedJob) status((job.account_read?job.message:'回顾已生成。')+'点击「查看报告」开始翻页。');
   }
 }
 if(['failed','cancelled','interrupted'].includes(job.state)){row.append(action('准备继续',async()=>{
   if(job.kind==='sync'){if($('syncProvider').value!==job.parameters.provider){$('syncProvider').value=job.parameters.provider;$('syncProvider').onchange();throw Error('已选择原平台，请填写该平台的网页登录凭据后再次点击准备继续。')};const data=syncData();await api(`/api/jobs/${job.id}/resume`,data);$('credential').value='';$('query').value='';status('正在继续同步。')}
   else{$('analysisSource').value=job.parameters.account_source?'account':'local';sourceChanged();$('mode').value=job.parameters.mode==='local'?'local':'ai';modeChanged();if(['aggregate','sample','full','professional'].includes(job.parameters.mode)){$('modeNote').textContent=({professional:'继续旧任务将按原预算分批提取、综合和复核，可能产生多次扣费。要使用一次调用，请新建 AI 分析。',aggregate:'继续旧任务：只发送统计数据。',sample:'继续旧任务：只发送抽样正文。',full:'继续旧任务：分批读取所选正文。'})[job.parameters.mode];$('full').classList.add('hidden');$('consentText').textContent='我同意旧任务按原配置向分析服务发送正文，并在启用复核时向复核服务发送引文和草稿。';$('reviewerPanel').classList.toggle('hidden',!job.parameters.reviewer);$('consentRow').classList.toggle('hidden',job.parameters.mode==='aggregate')}$('year').value=job.parameters.year||'';$('base_url').value=job.parameters.base_url||'';$('model').value=job.parameters.model||'';$('apiFormat').value=job.parameters.api_format||'openai';$('maxOutput').value=job.parameters.max_output_tokens||8192;$('apiVersion').value=job.parameters.api_version||'2026-10-21';$('workspaceId').value=job.parameters.workspace_id||'';const rev=job.parameters.reviewer;$('reviewEnabled').checked=!!rev;if(rev){$('reviewBase').value=rev.base_url||'';$('reviewModel').value=rev.model||'';$('reviewFormat').value=rev.api_format||'openai';$('reviewVersion').value=rev.api_version||'2026-10-21';$('reviewWorkspace').value=rev.workspace_id||''}resumeJob=job.id;$('analyze').textContent='继续该任务';status(job.parameters.mode==='local'?'已恢复本地分析配置。保持原账号连接，点击「继续该任务」。':'已恢复原模型配置。重新填写 API key 和正文授权后，点击「继续该任务」。');$('analyze').scrollIntoView({behavior:'smooth',block:'center'})}
 }))}
 nodes.push(row)}
 $('jobs').replaceChildren(...nodes);if(!nodes.length)$('jobs').textContent='暂无任务';initializedJobs=true;
 }catch(e){status(e.message,true)}finally{busyPolling=false}
}
$('rebuildLocal').onclick=()=>busy($('rebuildLocal'),async()=>{
 const job=await api(`/api/jobs/${resultJob}/rebuild-local`,{});
 submittedJob=job.id;
 status('正在用这份报告的原始快照重新生成本地版。');
 await pollJobs();$('jobsPanel').scrollIntoView({block:'start'});
});
$('showEvidence').onclick=()=>busy($('showEvidence'),async()=>{const value=await api(`/api/jobs/${resultJob}/evidence/${$('evidenceRef').value}`);const m=value.message;$('evidenceText').textContent=`${value.ref} · ${m.platform} · ${m.role} · ${m.created_at||'时间未知'}\n${m.title||''}\n\n${m.content}`});
function download(content,type,name){const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
$('htmlDownload').onclick=()=>download(result.html,'text/html','annual-report.html');$('mdDownload').onclick=()=>download(result.markdown,'text/markdown','annual-report.md');$('jsonDownload').onclick=()=>download(JSON.stringify(result.report,null,2),'application/json','annual-report.json');
refresh().then(pollJobs).catch(e=>status(e.message,true));setInterval(pollJobs,2000);
checkRuntime().catch(()=>{});
setInterval(pollConnection,1500);if(connectionId)pollConnection();

const accountPlatforms=new Map();
const methodNames={safari:'使用 Safari 完成 Google 登录',website:'Chromium 官网窗口（读取网页）',browser:'打开官方网页登录',credential:'使用已有登录凭据'};
async function loadPlatforms(){
 const {platforms}=await api('/api/platforms');
 $('platformNames').replaceChildren(...platforms.map(p=>new Option(p.name,p.id)));
 for(const p of platforms) if(p.connection_methods?.length) accountPlatforms.set(p.id,p);
 const order=['doubao','deepseek','chatgpt','kimi','qwen','glm','wenxin','claude','gemini','grok'];
 $('accountProvider').replaceChildren(...order.filter(id=>accountPlatforms.has(id)).map(id=>new Option(accountPlatforms.get(id).name,id)));
 const restored=sessionStorage.getItem('chatAnnualProvider');
 if(connectionId && accountPlatforms.has(restored))$('accountProvider').value=restored;
 $('accountProvider').onchange();
 const nodes=platforms.map(p=>{
   const row=document.createElement('details'), title=document.createElement('summary'), note=document.createElement('p');
   title.textContent=p.name+' · '+(p.native_import?'原生导入':'通用导入')+(p.connection_methods?.length?' / 可连接账号':'');
   note.textContent=p.notes;row.append(title,note);
   if(p.guide){const a=document.createElement('a');a.href=p.guide;a.textContent='平台导出说明';a.target='_blank';a.rel='noopener noreferrer';row.append(a)}
   return row;
 });
 $('platformCatalog').replaceChildren(...nodes);
}
$('apiFormat').onchange=()=>{$('base_url').placeholder={openai:'https://your-provider.example/v1',anthropic:'https://api.anthropic.com/v1',gemini:'https://generativelanguage.googleapis.com/v1beta'}[$('apiFormat').value]};loadPlatforms().catch(e=>status(e.message,true));

function sourceChanged(){modeChanged();const account=$('analysisSource').value==='account';$('year').disabled=account;$('plan').textContent=account?'查看选择范围':'查看本次用量范围';resumeJob=null;$('analyze').textContent='生成回顾'}
$('analysisSource').onchange=sourceChanged;
$('accountProvider').onchange=()=>{
 const platform=accountPlatforms.get($('accountProvider').value);
 if(!platform)return;
 $('connectMethod').replaceChildren(...platform.connection_methods.map(method=>new Option(methodNames[method],method)));
 const single=platform.connection_methods.length===1;
 $('connectMethod').classList.toggle('hidden',single);
 document.querySelector('label[for="connectMethod"]').classList.toggle('hidden',single);
 if(connectionState && connectionState.provider!==platform.id){
   $('accountStatus').textContent='';$('retryAccount').classList.add('hidden');$('disconnectAccount').classList.add('hidden');
   renderedConnection=null;selectedIds.clear();$('conversationPicker').classList.add('hidden');
 }
 $('connectMethod').value=platform.preferred_method||'browser';
 $('manualSafari').classList.add('hidden');
 $('chatgptLoginHelp').classList.toggle('hidden',!['chatgpt','gemini'].includes(platform.id));
 if(['chatgpt','gemini'].includes(platform.id)){
   const gemini=platform.id==='gemini';
   $('loginHelpText').textContent=gemini
     ? '如果 Google 拒绝此窗口，可以在日常浏览器登录 Google Takeout，导出 Gemini 活动并导入活动 JSON。'
     : '如果 Google 拒绝此窗口，可以在日常浏览器登录 ChatGPT，通过「设置 → 数据控制 → 导出数据」取得 ZIP。';
   $('exportGuide').textContent=gemini?'打开 Google Takeout':'ChatGPT 导出说明';
   $('exportGuide').href=gemini?'https://takeout.google.com/':'https://help.openai.com/en/articles/7260999-how-do-i-export-my-chatgpt-history-and-data';
 }
 $('connectMethod').onchange();
};
$('openFileImport').onclick=()=>{$('fileImportPanel').open=true;$('files').scrollIntoView({behavior:'smooth',block:'center'});$('files').focus()};
$('connectMethod').onchange=()=>{
 const method=$('connectMethod').value;
 $('accountCredentialRow').classList.toggle('hidden',method!=='credential');
 $('browserHint').classList.toggle('hidden',method==='credential');
 $('browserHint').textContent={
   safari:'在专用 Safari 窗口正常登录，展开历史侧栏或打开一段对话。回到这里点击“读取会话列表”。首次读取可能需要在 Safari 开发者设置允许来自 Apple 事件的 JavaScript。',
   website:'在 Chromium 完成官网登录，展开历史侧栏或打开对话后点击“读取会话列表”。该方式仅读取已加载的网页内容。',
   browser:$('accountProvider').value==='glm'
     ? '在智谱清言官网完成登录。如果出现「访问验证」，请在官网手动完成验证，直到可以看到自己的历史对话。'
     : '在 Chromium 完成登录，工作台将自动读取会话列表。选择和读取期间请保持窗口打开。'
 }[method]||'';
};
async function beginConnection(method){
 await checkRuntime();
 const credential=method==='credential'?$('accountCredential').value.trim():'';if(method==='credential'&&!credential)throw Error('请填写所选平台的登录凭据');
 let query;try{query=JSON.parse((method==='credential' && $('accountQuery').value)||'{}')}catch(e){throw Error('额外连接参数必须是 JSON 对象')}
 if(connectionId)await api(`/api/connections/${connectionId}/disconnect`,{});
 connectionId=null;connectionState=null;selectedIds.clear();renderedConnection=null;$('conversationPicker').classList.add('hidden');$('retryAccount').classList.add('hidden');sessionStorage.removeItem('chatAnnualConnection');
 const connection=await api('/api/connections',{provider:$('accountProvider').value,credential,query,method});connectionId=connection.id;sessionStorage.setItem('chatAnnualProvider',connection.provider);sessionStorage.setItem('chatAnnualConnection',connectionId);$('accountCredential').value='';$('accountQuery').value='';$('accountStatus').textContent=connection.message;$('disconnectAccount').classList.remove('hidden');await pollConnection();
}
$('connectAccount').onclick=()=>busy($('connectAccount'),()=>beginConnection($('connectMethod').value));
$('manualSafari').onclick=()=>busy($('manualSafari'),()=>beginConnection('safari'));
$('retryAccount').onclick=()=>busy($('retryAccount'),async()=>{if(!connectionId)return;await api(`/api/connections/${connectionId}/retry`,{});renderedConnection=null;$('conversationPicker').classList.add('hidden');$('retryAccount').classList.add('hidden');await pollConnection()});
$('disconnectAccount').onclick=()=>busy($('disconnectAccount'),async()=>{if(connectionId)await api(`/api/connections/${connectionId}/disconnect`,{});connectionId=null;connectionState=null;renderedConnection=null;selectedIds.clear();sessionStorage.removeItem('chatAnnualConnection');$('manualSafari').classList.add('hidden');$('conversationPicker').classList.add('hidden');$('disconnectAccount').classList.add('hidden');$('retryAccount').classList.add('hidden');$('accountStatus').textContent='已断开账号连接。正在执行的分析如需停止，请在任务列表取消。'});
async function pollConnection(){
 if(!connectionId||connectionPolling)return;connectionPolling=true;const requested=connectionId;
 try{
  const value=await api(`/api/connections/${requested}`);if(requested!==connectionId)return;connectionState=value;
  if(value.provider!==$('accountProvider').value)return;
  const manualFallback=accountPlatforms.get(value.provider)?.manual_safari && value.method==='browser' &&
    ['failed','awaiting_verification'].includes(value.state);
  $('manualSafari').classList.toggle('hidden',!manualFallback);
  $('retryAccount').textContent=value.state==='awaiting_login'?'读取会话列表':'重新读取列表';
  $('accountStatus').textContent=value.message;$('disconnectAccount').classList.remove('hidden');$('retryAccount').classList.toggle('hidden',!value.can_retry);
  if(value.state==='ready'&&renderedConnection!==value.id){
    const available=new Set(value.sessions.map(s=>s.id));
    selectedIds=new Set([...selectedIds].filter(id=>available.has(id)));
    renderedConnection=value.id;$('conversationPicker').classList.remove('hidden');$('analysisSource').value='account';sourceChanged();renderConversations()
  }
  if(value.state==='awaiting_verification')$('conversationPicker').classList.add('hidden');
  if(value.state==='failed'){$('conversationPicker').classList.add('hidden');$('accountStatus').textContent=value.message+(value.can_retry?' 登录窗口已保留，展开历史列表或处理官网提示后，点击“重新读取列表”。':' 请点击“连接账号”重新登录。')}
 }catch(e){if(requested===connectionId){connectionId=null;connectionState=null;sessionStorage.removeItem('chatAnnualConnection');$('conversationPicker').classList.add('hidden');$('retryAccount').classList.add('hidden');$('accountStatus').textContent=e.message}}
 finally{connectionPolling=false}
}
function visibleConversations(){const term=$('conversationSearch').value.trim().toLocaleLowerCase();return(connectionState?.sessions||[]).filter(s=>s.title.toLocaleLowerCase().includes(term))}
function renderConversations(){const nodes=visibleConversations().map(s=>{const label=document.createElement('label');label.style.cssText='padding:10px;border-bottom:1px solid #e1e7df;display:flex;gap:10px;align-items:center';const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=selectedIds.has(s.id);checkbox.onchange=()=>{if(checkbox.checked)selectedIds.add(s.id);else selectedIds.delete(s.id);$('selectionCount').textContent=`已选 ${selectedIds.size} / ${connectionState.sessions.length} 段会话`};const text=document.createElement('span');text.textContent=s.title;label.append(checkbox,text);return label});$('conversationList').replaceChildren(...nodes);if(!nodes.length)$('conversationList').textContent='没有匹配的会话';$('selectionCount').textContent=`已选 ${selectedIds.size} / ${connectionState?.sessions.length||0} 段会话`}
$('conversationSearch').oninput=renderConversations;$('selectVisible').onclick=()=>{for(const s of visibleConversations())selectedIds.add(s.id);renderConversations()};$('clearSelection').onclick=()=>{selectedIds.clear();renderConversations()};sourceChanged();

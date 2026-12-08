'use strict';
const $=id=>document.getElementById(id);
let result, resultJob, resumeJob, busyPolling=false, initializedJobs=false, connectionPolling=false;
const viewed=new Set();
let connectionId=sessionStorage.getItem('chatAnnualConnection'),connectionState=null,selectedIds=new Set(),renderedConnection=null;
function selectionData(){if($('analysisSource').value!=='account')return {};if(!connectionId||connectionState?.state!=='ready')throw Error('请先连接账号并等待会话列表加载');if(!selectedIds.size)throw Error('请至少勾选一段会话');return{connection_id:connectionId,selected_ids:[...selectedIds]}}
async function api(path,data){
  const response=await fetch(path,{method:data===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-Session-Token':sessionToken},...(data===undefined?{}:{body:JSON.stringify(data)})});
  const value=await response.json();if(!response.ok)throw Error(value.error||'请求失败');return value;
}
function status(text,error=false){$('status').textContent=text;$('status').classList.toggle('error',error)}
async function checkRuntime(){try{const runtime=await api('/api/runtime');if(runtime.browser_history_protocol!==5 || runtime.report_reader!==1)throw Error();$('runtimeStatus').textContent=`服务版本 ${runtime.version}`;return runtime}catch(e){const message='后端服务需要重启：请在启动服务的终端按 Control+C，重新运行启动命令，再刷新本页。';$('runtimeStatus').textContent=message;throw Error(message)}}
async function refresh(){const s=await api('/api/status');$('archive').textContent=`本地档案 · ${s.messages} 条消息`;const year=$('year').value;$('year').replaceChildren(new Option('全部年份',''),...s.years.map(y=>new Option(y,y)));$('year').value=s.years.includes(Number(year))?year:''}
function modeChanged(){
 const ai=$('mode').value==='professional';
 for(const id of ['reviewerPanel','llm','full','consentRow']) $(id).classList.toggle('hidden',!ai);
 $('consent').checked=false;
 $('modeNote').textContent=ai?'用你的模型逐批分析所选正文，核对引文，生成带来源的故事。':'全部在本机完成，从原话中挑选返场、改稿和常聊的话题。';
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
$('plan').onclick=()=>busy($('plan'),async()=>{if($('analysisSource').value==='account'){const scope=selectionData();status(`已选 ${scope.selected_ids.length} 段会话。正文读取后将检查调用上限，超过上限不会调用模型。`);return}const p=await api('/api/plan',{year:$('year').value,mode:$('mode').value});status(`覆盖 ${p.messages} 条消息，分成 ${p.batches} 批，预计 ${p.requests} 次模型请求。费用按所选服务商计费。`)});
function analysisData(){if($('mode').value==='local')return {...(resumeJob?{}:selectionData()),mode:'local',year:$('analysisSource').value==='account'?'':$('year').value};return{...(resumeJob?{}:selectionData()),year:$('analysisSource').value==='account'?'':$('year').value,mode:$('mode').value,base_url:$('base_url').value.trim(),model:$('model').value.trim(),api_key:$('api_key').value,consent:$('consent').checked,max_requests:Number($('max_requests').value),api_format:$('apiFormat').value,max_output_tokens:Number($('maxOutput').value),api_version:$('apiVersion').value,workspace_id:$('workspaceId').value.trim(),reviewer:$('mode').value==='professional'&&$('reviewEnabled').checked?{base_url:$('reviewBase').value.trim(),model:$('reviewModel').value.trim(),api_key:$('reviewKey').value,api_format:$('reviewFormat').value,api_version:$('reviewVersion').value,workspace_id:$('reviewWorkspace').value.trim()}:null}}
$('analyze').onclick=()=>busy($('analyze'),async()=>{const data=analysisData();if(resumeJob){delete data.selected_ids;if(connectionId)data.connection_id=connectionId}if(['sample','full','professional'].includes(data.mode)&&!$('consentRow').classList.contains('hidden')&&!data.consent)throw Error('请确认正文发送授权');const job=await api(resumeJob?`/api/jobs/${resumeJob}/resume`:'/api/analysis-jobs',data);$('api_key').value='';$('reviewKey').value='';resumeJob=null;$('analyze').textContent='生成回顾';status('分析已在后台开始，可以刷新页面，或在任务列表查看进度。');await pollJobs();$('jobsPanel').scrollIntoView({block:'start'})});
function action(label,fn){const b=document.createElement('button');b.className='secondary';b.textContent=label;b.onclick=()=>busy(b,fn);return b}
async function showResult(job){
 const value=await api(`/api/jobs/${job.id}/result`);
 if(value.sync){status(`已同步 ${value.sync.conversations} 段会话、${value.sync.messages} 条消息。\n${value.sync.warnings.join('\n')}`);await refresh();return}
 result=value;resultJob=job.id;const q=result.report.insights.quality_checks;$('qualitySummary').classList.toggle('hidden',!q);$('qualitySummary').textContent=q?`引文校验事实：${q.quoted_facts}；保留结论：${q.retained_findings}；剔除草稿结论：${q.removed_findings}。\n有结论的维度：${q.dimensions_with_findings} / ${q.dimensions_total}。这些检查不等于人工专业认证。`:'';$('readResult').href=readerUrl(job);$('result').classList.remove('hidden');
 const refs=Object.keys(result.report.insights.evidence_index||{});$('evidenceRef').replaceChildren(...refs.map(r=>new Option(r,r)));$('evidencePanel').classList.toggle('hidden',!refs.length);$('evidenceText').textContent='';status('回顾已生成。证据索引可以回到本地原消息核对。');
}
function readerUrl(job){return '/reports/'+encodeURIComponent(job.id)+'.html'}
function readerLink(job){
 const link=document.createElement('a');
 link.className='read-link';link.href=readerUrl(job);link.textContent='查看报告';
 return link;
}
async function pollJobs(){
 if(busyPolling)return;busyPolling=true;
 try{const value=await api('/api/jobs');const nodes=[];const states={queued:'等待',running:'运行中',cancelling:'正在取消',completed:'已完成',failed:'失败',cancelled:'已取消',interrupted:'已中断'};
 for(const job of value.jobs){const row=document.createElement('div');row.className='job';const title=document.createElement('strong');title.textContent=`${job.kind==='sync'?'历史同步':'对话回顾'} · ${states[job.state]||job.state} · ${job.created_at}`;row.append(title);const text=document.createElement('small');text.textContent=job.message;row.append(text);
 if(job.total){const progress=document.createElement('progress');progress.max=job.total;progress.value=job.completed;progress.setAttribute('aria-label','任务进度');row.append(progress)}
 if(['running','queued','cancelling'].includes(job.state)){row.append(action('取消',async()=>{await api(`/api/jobs/${job.id}/cancel`,{});await pollJobs()}))}
 if(job.state==='completed'){
   if(job.kind==='sync') row.append(action('查看同步结果',()=>showResult(job)));
   else row.append(readerLink(job),action('导出与证据',async()=>{await showResult(job);$('result').scrollIntoView()}));
   if(!viewed.has(job.id)){
     viewed.add(job.id);
     if(initializedJobs && job.kind==='sync') await showResult(job);
     if(initializedJobs && job.kind==='analysis') status('回顾已生成。点击任务旁的「查看报告」开始翻页。');
   }
 }
 if(['failed','cancelled','interrupted'].includes(job.state)){row.append(action('准备继续',async()=>{
   if(job.kind==='sync'){if($('syncProvider').value!==job.parameters.provider){$('syncProvider').value=job.parameters.provider;$('syncProvider').onchange();throw Error('已选择原平台，请填写该平台的网页登录凭据后再次点击准备继续。')};const data=syncData();await api(`/api/jobs/${job.id}/resume`,data);$('credential').value='';$('query').value='';status('正在继续同步。')}
   else{$('analysisSource').value=job.parameters.account_source?'account':'local';sourceChanged();$('mode').value=job.parameters.mode==='local'?'local':'professional';modeChanged();if(['aggregate','sample','full'].includes(job.parameters.mode)){$('modeNote').textContent=({aggregate:'继续旧任务：只发送统计数据。',sample:'继续旧任务：只发送抽样正文。',full:'继续旧任务：分批读取所选正文。'})[job.parameters.mode];$('reviewerPanel').classList.add('hidden');$('consentRow').classList.toggle('hidden',job.parameters.mode==='aggregate')}$('year').value=job.parameters.year||'';$('base_url').value=job.parameters.base_url||'';$('model').value=job.parameters.model||'';$('max_requests').value=job.parameters.max_requests||80;$('apiFormat').value=job.parameters.api_format||'openai';$('maxOutput').value=job.parameters.max_output_tokens||8192;$('apiVersion').value=job.parameters.api_version||'2026-10-21';$('workspaceId').value=job.parameters.workspace_id||'';const rev=job.parameters.reviewer;$('reviewEnabled').checked=!!rev;if(rev){$('reviewBase').value=rev.base_url||'';$('reviewModel').value=rev.model||'';$('reviewFormat').value=rev.api_format||'openai';$('reviewVersion').value=rev.api_version||'2026-10-21';$('reviewWorkspace').value=rev.workspace_id||''}resumeJob=job.id;$('analyze').textContent='继续该任务';status('已恢复原任务配置。请重新填写 API key；内容模式需要重新勾选正文授权，再点击继续该任务。');$('analyze').scrollIntoView({behavior:'smooth',block:'center'})}
 }))}
 nodes.push(row)}
 $('jobs').replaceChildren(...nodes);if(!nodes.length)$('jobs').textContent='暂无任务';initializedJobs=true;
 }catch(e){status(e.message,true)}finally{busyPolling=false}
}
$('showEvidence').onclick=()=>busy($('showEvidence'),async()=>{const value=await api(`/api/jobs/${resultJob}/evidence/${$('evidenceRef').value}`);const m=value.message;$('evidenceText').textContent=`${value.ref} · ${m.platform} · ${m.role} · ${m.created_at||'时间未知'}\n${m.title||''}\n\n${m.content}`});
function download(content,type,name){const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
$('htmlDownload').onclick=()=>download(result.html,'text/html','annual-report.html');$('mdDownload').onclick=()=>download(result.markdown,'text/markdown','annual-report.md');$('jsonDownload').onclick=()=>download(JSON.stringify(result.report,null,2),'application/json','annual-report.json');
refresh().then(pollJobs).catch(e=>status(e.message,true));setInterval(pollJobs,2000);
checkRuntime().catch(()=>{});
setInterval(pollConnection,1500);if(connectionId)pollConnection();

async function loadPlatforms(){const data=await api('/api/platforms');$('platformNames').replaceChildren(...data.platforms.map(p=>new Option(p.name,p.id)));const nodes=[];for(const p of data.platforms){const row=document.createElement('details');const title=document.createElement('summary');title.textContent=p.name+' · '+(p.native_import?'原生导入':'通用导入')+(p.credential_sync?' / 实验性凭据同步':'');const note=document.createElement('p');note.textContent=p.notes;row.append(title,note);if(p.guide){const a=document.createElement('a');a.href=p.guide;a.textContent='平台导出说明';a.target='_blank';a.rel='noopener noreferrer';row.append(a)}nodes.push(row)}$('platformCatalog').replaceChildren(...nodes)}
$('apiFormat').onchange=()=>{$('base_url').placeholder={openai:'https://your-provider.example/v1',anthropic:'https://api.anthropic.com/v1',gemini:'https://generativelanguage.googleapis.com/v1beta'}[$('apiFormat').value]};loadPlatforms().catch(e=>status(e.message,true));

function sourceChanged(){modeChanged();const account=$('analysisSource').value==='account';$('year').disabled=account;$('plan').textContent=account?'查看选择范围':'预估全量调用';resumeJob=null;$('analyze').textContent='生成回顾'}
$('analysisSource').onchange=sourceChanged;
$('accountProvider').onchange=()=>$('chatgptLoginHelp').classList.toggle('hidden',$('accountProvider').value!=='chatgpt');
$('accountProvider').onchange();
$('openFileImport').onclick=()=>{$('fileImportPanel').open=true;$('files').scrollIntoView({behavior:'smooth',block:'center'});$('files').focus()};
$('connectMethod').onchange=()=>{const browser=$('connectMethod').value==='browser';$('accountCredentialRow').classList.toggle('hidden',browser);$('browserHint').classList.toggle('hidden',!browser)};
$('connectMethod').onchange();
$('connectAccount').onclick=()=>busy($('connectAccount'),async()=>{
 await checkRuntime();
 const method=$('connectMethod').value,credential=$('accountCredential').value.trim();if(method==='credential'&&!credential)throw Error('请填写所选平台的登录凭据');
 let query;try{query=JSON.parse($('accountQuery').value||'{}')}catch(e){throw Error('额外连接参数必须是 JSON 对象')}
 if(connectionId)await api(`/api/connections/${connectionId}/disconnect`,{});
 connectionId=null;connectionState=null;selectedIds.clear();renderedConnection=null;$('conversationPicker').classList.add('hidden');$('retryAccount').classList.add('hidden');sessionStorage.removeItem('chatAnnualConnection');
 const connection=await api('/api/connections',{provider:$('accountProvider').value,credential,query,method});connectionId=connection.id;sessionStorage.setItem('chatAnnualConnection',connectionId);$('accountCredential').value='';$('accountQuery').value='';$('accountStatus').textContent=connection.message;$('disconnectAccount').classList.remove('hidden');await pollConnection();
});
$('retryAccount').onclick=()=>busy($('retryAccount'),async()=>{if(!connectionId)return;await api(`/api/connections/${connectionId}/retry`,{});renderedConnection=null;selectedIds.clear();$('conversationPicker').classList.add('hidden');$('retryAccount').classList.add('hidden');await pollConnection()});
$('disconnectAccount').onclick=()=>busy($('disconnectAccount'),async()=>{if(connectionId)await api(`/api/connections/${connectionId}/disconnect`,{});connectionId=null;connectionState=null;renderedConnection=null;selectedIds.clear();sessionStorage.removeItem('chatAnnualConnection');$('conversationPicker').classList.add('hidden');$('disconnectAccount').classList.add('hidden');$('retryAccount').classList.add('hidden');$('accountStatus').textContent='已断开账号连接。正在执行的分析如需停止，请在任务列表取消。'});
async function pollConnection(){
 if(!connectionId||connectionPolling)return;connectionPolling=true;const requested=connectionId;
 try{
  const value=await api(`/api/connections/${requested}`);if(requested!==connectionId)return;connectionState=value;
  $('accountStatus').textContent=value.message;$('disconnectAccount').classList.remove('hidden');$('retryAccount').classList.toggle('hidden',!value.can_retry);
  if(value.state==='ready'&&renderedConnection!==value.id){renderedConnection=value.id;$('conversationPicker').classList.remove('hidden');$('analysisSource').value='account';sourceChanged();renderConversations()}
  if(value.state==='failed'){$('conversationPicker').classList.add('hidden');$('accountStatus').textContent=value.message+(value.can_retry?' 登录窗口已保留，处理网页中的验证或网络提示后，点击“重新读取列表”。':' 请点击“连接账号”重新登录。')}
 }catch(e){if(requested===connectionId){connectionId=null;connectionState=null;sessionStorage.removeItem('chatAnnualConnection');$('conversationPicker').classList.add('hidden');$('retryAccount').classList.add('hidden');$('accountStatus').textContent=e.message}}
 finally{connectionPolling=false}
}
function visibleConversations(){const term=$('conversationSearch').value.trim().toLocaleLowerCase();return(connectionState?.sessions||[]).filter(s=>s.title.toLocaleLowerCase().includes(term))}
function renderConversations(){const nodes=visibleConversations().map(s=>{const label=document.createElement('label');label.style.cssText='padding:10px;border-bottom:1px solid #e1e7df;display:flex;gap:10px;align-items:center';const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=selectedIds.has(s.id);checkbox.onchange=()=>{if(checkbox.checked)selectedIds.add(s.id);else selectedIds.delete(s.id);$('selectionCount').textContent=`已选 ${selectedIds.size} / ${connectionState.sessions.length} 段会话`};const text=document.createElement('span');text.textContent=s.title;label.append(checkbox,text);return label});$('conversationList').replaceChildren(...nodes);if(!nodes.length)$('conversationList').textContent='没有匹配的会话';$('selectionCount').textContent=`已选 ${selectedIds.size} / ${connectionState?.sessions.length||0} 段会话`}
$('conversationSearch').oninput=renderConversations;$('selectVisible').onclick=()=>{for(const s of visibleConversations())selectedIds.add(s.id);renderConversations()};$('clearSelection').onclick=()=>{selectedIds.clear();renderConversations()};sourceChanged();

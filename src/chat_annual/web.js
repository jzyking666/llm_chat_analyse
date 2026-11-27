'use strict';
const $=id=>document.getElementById(id);
let result, resultJob, resumeJob, busyPolling=false, initializedJobs=false;
const viewed=new Set();
async function api(path,data){
  const response=await fetch(path,{method:data===undefined?'GET':'POST',headers:{'Content-Type':'application/json','X-Session-Token':sessionToken},...(data===undefined?{}:{body:JSON.stringify(data)})});
  const value=await response.json();if(!response.ok)throw Error(value.error||'请求失败');return value;
}
function status(text,error=false){$('status').textContent=text;$('status').classList.toggle('error',error)}
async function refresh(){const s=await api('/api/status');$('archive').textContent=`本地档案 · ${s.messages} 条消息`;const year=$('year').value;$('year').replaceChildren(new Option('全部年份',''),...s.years.map(y=>new Option(y,y)));$('year').value=s.years.includes(Number(year))?year:''}
function modeChanged(){const m=$('mode').value;$('reviewerPanel').classList.toggle('hidden',m!=='professional');$('llm').classList.toggle('hidden',m==='local');$('full').classList.toggle('hidden',!['full','professional'].includes(m));$('consentRow').classList.toggle('hidden',!['sample','full','professional'].includes(m));$('consent').checked=false;$('modeNote').textContent={local:'全部在本地计算，无需 API key。',aggregate:'发送计数和时间分布；不发送正文、标题和关键词。',sample:'抽样最多 80 条消息。结论只反映样本。',full:'覆盖所有选定的用户和助手消息，长消息会拆分；汇总会损失部分细节。',professional:'完整正文参与事实提取；引文精确匹配后按七个维度分析，再过滤缺乏支持的结论。它不是人工专业认证。'}[m];resumeJob=null;$('analyze').textContent='生成回顾'}
$('mode').onchange=modeChanged;
$('year').onchange=()=>{resumeJob=null;$('analyze').textContent='生成回顾'};
$('syncProvider').onchange=()=>$('doubaoQuery').classList.toggle('hidden',$('syncProvider').value!=='doubao');
async function busy(button,fn){button.disabled=true;try{await fn()}catch(e){status(e.message,true)}finally{button.disabled=false}}
$('import').onclick=()=>busy($('import'),async()=>{
 const files=[...$('files').files];if(!files.length)throw Error('请先选择档案文件');if(files.reduce((sum,f)=>sum+f.size,0)>46*1024*1024)throw Error('文件总大小超过页面上传上限，请分次导入或使用 CLI');status('正在导入和去重…');const payload=[];
 for(const f of files){const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(Error('无法读取文件'));reader.readAsDataURL(f)});payload.push({name:f.name,data:encoded})}
 await api('/api/import',{files:payload,platform:$('platform').value,mapping:$('mapping').value.trim()?JSON.parse($('mapping').value):null});await refresh();status('导入完成，已合并到本地档案。');
});
function syncData(){const credential=$('credential').value.trim();if(!credential)throw Error('请填写自己的网页登录凭据');let query;try{query=JSON.parse($('query').value||'{}')}catch(e){throw Error('设备参数必须是合法 JSON 对象')};return{provider:$('syncProvider').value,credential,query,conversation_ids:$('conversationIds').value.split(',').map(x=>x.trim()).filter(Boolean)}}
$('sync').onclick=()=>busy($('sync'),async()=>{const job=await api('/api/sync',syncData());$('credential').value='';$('query').value='';status('历史同步已在后台开始。');await pollJobs()});
$('plan').onclick=()=>busy($('plan'),async()=>{const p=await api('/api/plan',{year:$('year').value,mode:$('mode').value});status(`覆盖 ${p.messages} 条消息，分成 ${p.batches} 批，预计 ${p.requests} 次模型请求。费用按所选服务商计费。`)});
function analysisData(){return{year:$('year').value,mode:$('mode').value,base_url:$('base_url').value.trim(),model:$('model').value.trim(),api_key:$('api_key').value,consent:$('consent').checked,max_requests:Number($('max_requests').value),api_format:$('apiFormat').value,max_output_tokens:Number($('maxOutput').value),api_version:$('apiVersion').value,workspace_id:$('workspaceId').value.trim(),reviewer:$('mode').value==='professional'&&$('reviewEnabled').checked?{base_url:$('reviewBase').value.trim(),model:$('reviewModel').value.trim(),api_key:$('reviewKey').value,api_format:$('reviewFormat').value,api_version:$('reviewVersion').value,workspace_id:$('reviewWorkspace').value.trim()}:null}}
$('analyze').onclick=()=>busy($('analyze'),async()=>{const data=analysisData();if(['sample','full','professional'].includes(data.mode)&&!data.consent)throw Error('请确认正文发送授权');const job=await api(resumeJob?`/api/jobs/${resumeJob}/resume`:'/api/analysis-jobs',data);$('api_key').value='';$('reviewKey').value='';resumeJob=null;$('analyze').textContent='生成回顾';status('分析已在后台开始，可以刷新页面，或在任务列表查看进度。');await pollJobs()});
function action(label,fn){const b=document.createElement('button');b.className='secondary';b.textContent=label;b.onclick=()=>busy(b,fn);return b}
async function showResult(job){
 const value=await api(`/api/jobs/${job.id}/result`);
 if(value.sync){status(`已同步 ${value.sync.conversations} 段会话、${value.sync.messages} 条消息。\n${value.sync.warnings.join('\n')}`);await refresh();return}
 result=value;resultJob=job.id;const q=result.report.insights.quality_checks;$('qualitySummary').classList.toggle('hidden',!q);$('qualitySummary').textContent=q?`引文校验事实：${q.quoted_facts}；保留结论：${q.retained_findings}；剔除草稿结论：${q.removed_findings}。\n有结论的维度：${q.dimensions_with_findings} / ${q.dimensions_total}。这些检查不等于人工专业认证。`:'';$('preview').srcdoc=result.html;$('result').classList.remove('hidden');
 const refs=Object.keys(result.report.insights.evidence_index||{});$('evidenceRef').replaceChildren(...refs.map(r=>new Option(r,r)));$('evidencePanel').classList.toggle('hidden',!refs.length);$('evidenceText').textContent='';status('回顾已生成。证据索引可以回到本地原消息核对。');
}
async function pollJobs(){
 if(busyPolling)return;busyPolling=true;
 try{const value=await api('/api/jobs');const nodes=[];const states={queued:'等待',running:'运行中',cancelling:'正在取消',completed:'已完成',failed:'失败',cancelled:'已取消',interrupted:'已中断'};
 for(const job of value.jobs){const row=document.createElement('div');row.className='job';const title=document.createElement('strong');title.textContent=`${job.kind==='sync'?'历史同步':'对话回顾'} · ${states[job.state]||job.state} · ${job.created_at}`;row.append(title);const text=document.createElement('small');text.textContent=job.message;row.append(text);
 if(job.total){const progress=document.createElement('progress');progress.max=job.total;progress.value=job.completed;progress.setAttribute('aria-label','任务进度');row.append(progress)}
 if(['running','queued','cancelling'].includes(job.state)){row.append(action('取消',async()=>{await api(`/api/jobs/${job.id}/cancel`,{});await pollJobs()}))}
 if(job.state==='completed'){row.append(action(job.kind==='sync'?'查看同步结果':'查看报告',()=>showResult(job)));if(!viewed.has(job.id)){viewed.add(job.id);if(initializedJobs)await showResult(job)}}
 if(['failed','cancelled','interrupted'].includes(job.state)){row.append(action('准备继续',async()=>{
   if(job.kind==='sync'){if($('syncProvider').value!==job.parameters.provider){$('syncProvider').value=job.parameters.provider;$('syncProvider').onchange();throw Error('已选择原平台，请填写该平台的网页登录凭据后再次点击准备继续。')};const data=syncData();await api(`/api/jobs/${job.id}/resume`,data);$('credential').value='';$('query').value='';status('正在继续同步。')}
   else{$('mode').value=job.parameters.mode;modeChanged();$('year').value=job.parameters.year||'';$('base_url').value=job.parameters.base_url||'';$('model').value=job.parameters.model||'';$('max_requests').value=job.parameters.max_requests||80;$('apiFormat').value=job.parameters.api_format||'openai';$('maxOutput').value=job.parameters.max_output_tokens||8192;$('apiVersion').value=job.parameters.api_version||'2026-10-21';$('workspaceId').value=job.parameters.workspace_id||'';const rev=job.parameters.reviewer;$('reviewEnabled').checked=!!rev;if(rev){$('reviewBase').value=rev.base_url||'';$('reviewModel').value=rev.model||'';$('reviewFormat').value=rev.api_format||'openai';$('reviewVersion').value=rev.api_version||'2026-10-21';$('reviewWorkspace').value=rev.workspace_id||''}resumeJob=job.id;$('analyze').textContent='继续该任务';status('已恢复原任务配置。请重新填写 API key；内容模式需要重新勾选正文授权，再点击继续该任务。');$('analyze').scrollIntoView({behavior:'smooth',block:'center'})}
 }))}
 nodes.push(row)}
 $('jobs').replaceChildren(...nodes);if(!nodes.length)$('jobs').textContent='暂无任务';initializedJobs=true;
 }catch(e){status(e.message,true)}finally{busyPolling=false}
}
$('showEvidence').onclick=()=>busy($('showEvidence'),async()=>{const value=await api(`/api/jobs/${resultJob}/evidence/${$('evidenceRef').value}`);const m=value.message;$('evidenceText').textContent=`${value.ref} · ${m.platform} · ${m.role} · ${m.created_at||'时间未知'}\n${m.title||''}\n\n${m.content}`});
function download(content,type,name){const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
$('htmlDownload').onclick=()=>download(result.html,'text/html','annual-report.html');$('mdDownload').onclick=()=>download(result.markdown,'text/markdown','annual-report.md');$('jsonDownload').onclick=()=>download(JSON.stringify(result.report,null,2),'application/json','annual-report.json');
refresh().then(pollJobs).catch(e=>status(e.message,true));setInterval(pollJobs,2000);

async function loadPlatforms(){const data=await api('/api/platforms');$('platformNames').replaceChildren(...data.platforms.map(p=>new Option(p.name,p.id)));const nodes=[];for(const p of data.platforms){const row=document.createElement('details');const title=document.createElement('summary');title.textContent=p.name+' · '+(p.native_import?'原生导入':'通用导入')+(p.credential_sync?' / 实验性凭据同步':'');const note=document.createElement('p');note.textContent=p.notes;row.append(title,note);if(p.guide){const a=document.createElement('a');a.href=p.guide;a.textContent='平台导出说明';a.target='_blank';a.rel='noopener noreferrer';row.append(a)}nodes.push(row)}$('platformCatalog').replaceChildren(...nodes)}
$('apiFormat').onchange=()=>{$('base_url').placeholder={openai:'https://your-provider.example/v1',anthropic:'https://api.anthropic.com/v1',gemini:'https://generativelanguage.googleapis.com/v1beta'}[$('apiFormat').value]};loadPlatforms().catch(e=>status(e.message,true));

'use strict';
(() => {
const queuePages={targets:'Targets',practice:'Practice',check:'Check first',archive:'Closed / excluded'};
const pageMeta={
  dashboard:['WORKSPACE','All jobs','Complete job registry'],
  targets:['WORKSPACE','Targets','Target roles · application order'],
  practice:['WORKSPACE','Practice','Interviews and preparation'],
  check:['WORKSPACE','Check first','Location, listing activity and technical gaps'],
  pipeline:['WORKSPACE','Pipeline','Active applications by stage'],
  due:['WORKSPACE','Due / follow-up','Deadlines and follow-ups within seven days'],
  archive:['WORKSPACE','Archive','Closed and excluded opportunities'],
  imports:['DATA OPS','Import / export','CSV and workbook exchange']
};
const pageIcon={dashboard:'▦',targets:'◎',practice:'◇',check:'△',pipeline:'▥',due:'◷',archive:'⊘'};
const queueClass={'Targets':'targets','Practice':'practice','Check first':'check','Closed / excluded':'closed'};
const labels={company:'Company',title:'Job title',url:'Application URL',queue:'Queue',rank_order:'Priority',seniority:'Seniority',region:'Region',remote:'Work mode / location',technology:'Tasks / technologies',salary:'Employer compensation',difficulty:'Difficulty (0–100)',verification:'Listing verification',deadline:'Deadline',assessment:'Assessment / gap',direction:'Direction',source:'Source',market_salary:'Market benchmark',extra_source:'Additional source',verification_url:'Verification source',status:'Application status',notes:'Personal notes',follow_up:'Next contact',contact:'Recruiter / contact',applied_at:'Application date',pinned:'Pinned'};
const sourceFields=['company','title','url','queue','rank_order','direction','seniority','region','remote','salary','difficulty','deadline','technology','verification','assessment','source','market_salary','verification_url','extra_source'];
const trackingFields=['status','applied_at','follow_up','contact','notes','pinned'];
let filters={direction:'',status:'',sort:'priority',pinned:false,search:''},selected=new Set(),view='list',batch=null,history=[],fileGeneration=0,detailGeneration=0;

const canWrite=()=>state?.write?.includes('jobs');
const resumeOf=j=>Object.hasOwn(state.resumes||{},j.id)?state.resumes[j.id]:null;
const resumeBadge=j=>resumeOf(j)?'<span class="tag jt-cv-badge">CV</span>':'';
const find=id=>state.jobs.find(j=>j.id===id);
const active=j=>!['Not applied','Rejected','Withdrawn','Accepted','Paused'].includes(j.status);
const pending=j=>!['Rejected','Withdrawn','Accepted'].includes(j.status);
const options=(items,selected,first)=>`${first!==undefined?`<option value="">${esc(first)}</option>`:''}${items.map(x=>`<option value="${attr(x)}" ${x===selected?'selected':''}>${esc(x)}</option>`).join('')}`;
const link=(url,label='Apply ↗',cls='apply')=>{try{let u=new URL(url);return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password?`<a class="${cls}" href="${attr(u.href)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`:''}catch{return ''}};
const days=d=>d?Math.round((Date.parse(d+'T00:00:00Z')-Date.parse(state.today+'T00:00:00Z'))/86400000):Infinity;
const due=j=>pending(j)&&((j.queue!=='Closed / excluded'&&j.status==='Not applied'&&days(j.deadline)<=7)||days(j.follow_up)<=7);
const dateTag=d=>!d?'<span class="date-small">—</span>':`<span class="${days(d)<0?'tag bad':days(d)<=7?'tag warn':'date-small'}">${esc(d)}</span>`;
const listTitle=(pageMeta[page]||pageMeta.dashboard)[1];
const listSub=(pageMeta[page]||pageMeta.dashboard)[2];
const queueTag=j=>`<span class="tag ${queueClass[j.queue]||''}">${esc(j.queue)}${j.rank_order!=null?` #${esc(j.rank_order)}`:''}</span>`;
const checkbox=j=>canWrite()?`<input type="checkbox" aria-label="Select job" data-jt-select="${attr(j.id)}" ${selected.has(j.id)?'checked':''}>`:'';
const pin=j=>canWrite()?`<button class="icon-btn ${j.pinned?'on':''}" data-jt-pin="${attr(j.id)}" aria-label="Toggle pin" aria-pressed="${!!j.pinned}">${j.pinned?'★':'☆'}</button>`:j.pinned?'★':'';
const difficulty=j=>j.difficulty==null?'—':`<div class="difficulty"><b>${esc(j.difficulty)}</b> / 100<div class="meter"><i style="width:${Number(j.difficulty)}%"></i></div></div>`;
const statusControl=j=>canWrite()?`<select class="status-select" aria-label="Application status" data-jt-status="${attr(j.id)}">${options(state.statuses,j.status)}</select>`:`<span class="tag good">${esc(j.status)}</span>`;
const details=j=>`${link(j.url,'Apply ↗','apply')} <button class="icon-btn" data-jt-detail="${attr(j.id)}" aria-label="Details">›</button>`;

function rows(){
  let q=filters.search.trim().toLowerCase();
  return state.jobs
    .filter(j=>(page==='dashboard'||(page==='pipeline'?active(j):page==='due'?due(j):j.queue===queuePages[page]))
      &&(!q||[j.company,j.title,j.technology,j.region,j.remote,j.assessment,j.notes,j.contact,j.direction,j.verification,j.salary].join(' ').toLowerCase().includes(q))
      &&(!filters.direction||filters.direction===j.direction)
      &&(!filters.status||filters.status===j.status)
      &&(!filters.pinned||j.pinned))
    .sort((a,b)=>Number(b.pinned)-Number(a.pinned)
      ||(filters.sort==='difficulty'?(a.difficulty??101)-(b.difficulty??101)
      :filters.sort==='deadline'?(a.deadline||a.follow_up||'9999').localeCompare(b.deadline||b.follow_up||'9999')
      :filters.sort==='updated'?b.updated_at.localeCompare(a.updated_at)
      :filters.sort==='company'?a.company.localeCompare(b.company)
      :state.queues.indexOf(a.queue)-state.queues.indexOf(b.queue)||(a.rank_order??999999)-(b.rank_order??999999))
      ||a.company.localeCompare(b.company)||a.title.localeCompare(b.title));
}

function hero(){
  return `<section class="hero"><div><div class="eyebrow"><span class="live-dot"></span>${esc(pageMeta[page]?.[0]||'WORKSPACE')} / ${esc(listTitle.toUpperCase())}</div><h1>${esc(listTitle)}<span class="accent">.</span></h1><p>${esc(listSub)}</p></div><div class="hero-meta">${esc(state.today||'')}<span>Local data · ${esc(new Date().toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'}))}</span></div></section>`;
}
function stats(){
  const data=[
    ['dashboard','Registry',state.jobs.length,'Total records'],
    ['targets','Targets',state.jobs.filter(j=>j.queue==='Targets').length,'Target jobs'],
    ['pipeline','Pipeline',state.jobs.filter(active).length,'Active applications'],
    ['check','Verify',state.jobs.filter(j=>j.queue==='Check first').length,'Require verification'],
    ['due','Due',state.jobs.filter(due).length,'Within 7 days']
  ];
  return `<div class="stats">${data.map(([p,l,n,s])=>`<button class="stat" data-nav="${attr(p)}"><div class="label">${esc(l.toUpperCase())}<span>${esc(pageIcon[p]||'•')}</span></div><strong>${String(n).padStart(2,'0')}</strong><small>${esc(s)}</small></button>`).join('')}</div>`;
}
function attention(){
  const total=state.jobs.filter(due).length;
  if(!total) return '';
  return `<div class="attention"><span>◷</span><strong>${total} records require attention</strong><span>Deadlines and follow-ups within seven days or overdue.</span><button data-nav="due">Open →</button></div>`;
}
function tools(list,dirs){
  return `<div class="workspace"><div class="toolbar jt-tools"><div class="search-wrap"><span>⌕</span><input id="jt-search" aria-label="Search jobs" placeholder="Company, role, stack…" value="${attr(filters.search)}"><kbd>/</kbd></div><select id="jt-direction" aria-label="Direction">${options(dirs,filters.direction,'All directions')}</select><select id="jt-filter" aria-label="Status">${options(state.statuses,filters.status,'All statuses')}</select><select id="jt-sort" aria-label="Sort">${options(['priority','difficulty','deadline','company','updated'],filters.sort)}</select><label class="toggle"><input type="checkbox" id="jt-pinned" ${filters.pinned?'checked':''}> Pinned</label><div class="spacer"></div><div class="view-switch"><button data-jt-view="list" class="${view==='list'?'active':''}"><span>List</span></button><button data-jt-view="cards" class="${view==='cards'?'active':''}"><span>Cards</span></button><button data-jt-view="board" class="${view==='board'?'active':''}"><span>Pipeline</span></button></div></div><div class="secondary-toolbar toolbar">${canWrite()?`<label class="toggle"><input type="checkbox" id="jt-all" ${list.length&&list.every(j=>selected.has(j.id))?'checked':''}> Select visible</label><span>${selected.size} selected</span><select id="jt-bulk-queue" aria-label="Bulk queue">${options(state.queues,'','Move to queue…')}</select><select id="jt-bulk-status" aria-label="Bulk status">${options(state.statuses,'','Change status…')}</select><button data-jt-clear class="button ghost small">Clear selection</button>`:''}<span class="spacer"></span><span class="muted">${list.length} matching jobs</span></div><div class="jobs">`;
}

function listView(list){
  return `<div class="table-scroll"><table><thead><tr><th></th><th>COMPANY / ROLE</th><th>QUEUE</th><th class="hide-medium">LOCATION / SENIORITY</th><th class="hide-small">DIFFICULTY</th><th>APPLICATION</th><th class="hide-small">DUE</th><th>ACTIONS</th></tr></thead><tbody>${list.map(j=>`<tr><td>${checkbox(j)}</td><td class="role-cell"><div class="company">${esc(j.company)} ${resumeBadge(j)}</div><button class="job-title" data-jt-detail="${attr(j.id)}">${esc(j.title)}</button><div class="job-region">${esc(j.direction||'')}</div><div class="job-region salary-line" title="${esc(j.salary||'Compensation not listed')}">${esc(j.salary||'Compensation not listed')}</div></td><td>${queueTag(j)}</td><td class="hide-medium"><div>${esc(j.remote||j.region||'Location not specified')}</div><div class="job-region">${esc(j.seniority||'')}</div></td><td class="hide-small">${difficulty(j)}</td><td>${statusControl(j)}</td><td class="hide-small"><div>Deadline ${dateTag(j.deadline)}</div><div>Follow-up ${dateTag(j.follow_up)}</div></td><td><div class="actions">${pin(j)}${details(j)}</div></td></tr>`).join('')}</tbody></table></div>`;
}
function card(j){
  return `<article class="job-card"><div class="card-top">${checkbox(j)}<div class="company">${esc(j.company)} ${resumeBadge(j)}</div><div class="spacer"></div>${pin(j)}</div><button class="job-title" data-jt-detail="${attr(j.id)}">${esc(j.title)}</button><div class="card-tags">${queueTag(j)}<span class="tag">${esc(j.seniority||'—')}</span></div><div class="job-region">${esc(j.remote||j.region||'Location not specified')}</div><div class="card-desc">${esc(j.technology||j.assessment||'Technologies not specified')}</div><div class="card-info"><span>${esc(j.salary||'Compensation not listed')}</span>${difficulty(j)}</div><div class="card-info"><span>Deadline ${dateTag(j.deadline)}</span><span>Follow-up ${dateTag(j.follow_up)}</span></div><div class="card-bottom">${statusControl(j)}<div class="actions">${link(j.url,'Apply ↗','apply')}<button class="icon-btn" data-jt-detail="${attr(j.id)}" aria-label="Details">›</button></div></div></article>`;
}
function cards(list){return `<div class="cards">${list.map(card).join('')||empty('No matching jobs.')}</div>`;}
function board(list){
  const statuses=state.statuses.filter(s=>list.some(j=>j.status===s));
  return `<div class="board">${statuses.map(s=>`<section class="lane"><h3>${esc(s)}<span>${list.filter(j=>j.status===s).length}</span></h3>${list.filter(j=>j.status===s).map(card).join('')||'<div class="empty">No jobs</div>'}</section>`).join('')}</div>`;
}

function jobs(){
  const list=rows(),dirs=[...new Set([...state.directions,...state.jobs.map(j=>j.direction).filter(Boolean)])];
  const body=!state.jobs.length
    ? `<div class="empty"><strong>No jobs yet</strong><small>Import a CSV/XLSX file or create the first record manually.</small>${canWrite()?`<div class="empty-actions"><button class="button primary" data-nav="imports">Import CSV</button><button class="button ghost" data-jt-new>New job</button></div>`:''}</div>`
    : view==='cards'?cards(list):view==='board'?board(list):listView(list);
  return `${hero()}${stats()}${attention()}${tools(list,dirs)}${body}</div></div>`;
}

function field(k,j){
  let v=j?.[k]??'',el;
  if(k==='queue'||k==='status')el=`<select name="${k}">${options(k==='queue'?state.queues:state.statuses,v)}</select>`;
  else if(k==='pinned')el=`<select name="pinned"><option value="0" ${!v?'selected':''}>No</option><option value="1" ${v?'selected':''}>Yes</option></select>`;
  else if(['technology','verification','assessment','notes'].includes(k))el=`<textarea name="${k}" maxlength="30000">${esc(v)}</textarea>`;
  else el=`<input name="${k}" type="${['deadline','follow_up','applied_at'].includes(k)?'date':['rank_order','difficulty'].includes(k)?'number':['url','verification_url'].includes(k)?'url':'text'}" ${['company','title','url'].includes(k)?'required':''} ${k==='difficulty'?'min="0" max="100"':k==='rank_order'?'min="0" max="1000000"':''} value="${attr(v)}">`;
  return formField('jobs',k,labels[k],el,['technology','verification','assessment','notes','url'].includes(k));
}

async function refresh(){await load();selected=new Set([...selected].filter(id=>find(id)));render();}
async function save(j,values){await api('/api/record',{table:'jobs',...(j?{id:j.id,rev:j.rev}:{}),request_id:crypto.randomUUID(),values});await refresh();}
function edit(j,tracking=false){if(!canWrite())return;let fs=tracking?trackingFields:sourceFields;showModal(`<div class="row"><h2>${tracking?'Track application':j?'Edit job':'New job'}</h2><button data-close>Close</button></div><form id="jt-edit"><div class="formgrid">${fs.map(k=>field(k,j||{queue:'Check first',status:'Not applied'})).join('')}</div><p class="error" id="jt-error"></p><button class="primary">Save</button></form>`);$('#jt-edit').onsubmit=async e=>{e.preventDefault();if(saving)return;saving=true;let f=e.currentTarget;try{await save(j,Object.fromEntries(new FormData(f)));modal.close();toast('Job saved')}catch(err){$('#jt-error').textContent=err.message}finally{saving=false}}}
function resumeSection(j){
  if(!canWrite())return '';
  const cv=resumeOf(j);
  const url=cv?'/api/jobs/resume/download?'+new URLSearchParams({id:j.id,attachment:cv.attachment_id}):'';
  return `<section class="jt-resume" aria-label="Submitted CV"><h3>Submitted CV</h3>${cv?`<div class="jt-resume-file"><a href="${attr(url)}" download>${esc(cv.filename)}</a><small>${Math.ceil(cv.size/1024)} KiB · ${esc(cv.uploaded_at.slice(0,10))} UTC</small></div>`:'<p class="muted">No CV attached.</p>'}<form id="jt-resume-form"><label for="jt-resume-file">${cv?'Replace CV':'Attach CV'} · PDF / DOCX · max 5 MiB</label><div class="jt-resume-controls"><input id="jt-resume-file" type="file" accept=".pdf,.docx" required><button class="button primary small" type="submit">${cv?'Replace':'Attach'}</button>${cv?'<button type="button" class="button ghost small" id="jt-resume-remove">Remove</button>':''}</div><p class="error" id="jt-resume-error" role="alert"></p></form></section>`;
}
function bindResume(j){
  const form=$('#jt-resume-form');if(!form)return;
  const cv=resumeOf(j),input=$('#jt-resume-file'),error=$('#jt-resume-error');
  async function submit(operation){
    if(saving)return;
    if(operation==='remove'&&!window.confirm('Remove the attached CV?'))return;
    const file=input.files[0];
    if(operation==='attach'&&(!file||!file.size||file.size>5*1024*1024||!/\.(pdf|docx)$/i.test(file.name))){error.textContent='Choose a nonempty PDF or DOCX up to 5 MiB.';return;}
    saving=true;error.textContent='';const controls=[...form.querySelectorAll('input,button')];controls.forEach(x=>x.disabled=true);
    let result;
    try{
      const payload={job_id:j.id,operation,expected:cv?.attachment_id??null};
      if(operation==='attach'){
        const bytes=new Uint8Array(await file.arrayBuffer()),parts=[];
        for(let i=0;i<bytes.length;i+=32768)parts.push(String.fromCharCode(...bytes.subarray(i,i+32768)));
        Object.assign(payload,{filename:file.name,data:btoa(parts.join(''))});
      }
      result=await api('/api/jobs/resume',payload);
    }catch(e){error.textContent=e.message;}
    finally{saving=false;controls.forEach(x=>x.disabled=false);}
    if(!result)return;
    // Reflect committed metadata even if refreshing the full registry fails.
    state.resumes={...state.resumes,[j.id]:result.resume};
    if(!result.resume)delete state.resumes[j.id];
    try{
      renderView();
      if(modal.open&&form.isConnected)await detail(find(j.id)||j);
      toast(operation==='remove'?'CV removed':'CV attached');
    }catch(e){toast('CV change saved. Refresh the registry.');}
  }
  form.onsubmit=e=>{e.preventDefault();submit('attach');};
  const remove=$('#jt-resume-remove');if(remove)remove.onclick=()=>submit('remove');
}
async function detail(j){const generation=++detailGeneration;showModal(`<div class="row"><h2>${esc(j.company)} · ${esc(j.title)}</h2><button data-close>Close</button></div><div class="tools">${link(j.url,'Apply ↗','button ghost small')}${canWrite()?`<button data-jt-edit="${attr(j.id)}" class="button ghost small">Edit listing</button><button class="button primary small" data-jt-track="${attr(j.id)}">Track application</button>`:''}${link(j.verification_url,'Verification source ↗','button ghost small')}</div>${resumeSection(j)}<dl class="jt-details">${[...sourceFields,...trackingFields].filter(k=>k!=='url').map(k=>`<dt>${esc(labels[k])}</dt><dd>${k==='verification_url'||k==='extra_source'?link(j[k],j[k],'')||esc(j[k]||'—'):esc(j[k]??'—')}</dd>`).join('')}</dl>${state.role==='admin'?'<h3>Activity</h3><div id="jt-history">Loading…</div>':''}`);bindResume(j);if(state.role==='admin')try{let a=await api('/api/jobs/history?id='+encodeURIComponent(j.id));if(generation===detailGeneration&&$('#jt-history'))$('#jt-history').innerHTML=a.map(r=>`<details><summary>${esc(r.at)} · ${esc(r.action)}</summary><pre>${esc(JSON.stringify({before:r.before_json?JSON.parse(r.before_json):null,after:r.after_json?JSON.parse(r.after_json):null},null,2))}</pre></details>`).join('')||'No events.'}catch(e){if(generation===detailGeneration&&$('#jt-history'))$('#jt-history').textContent=e.message}}
async function bulk(field,value){if(!value||!selected.size)return;const items=[...selected].map(id=>find(id)).filter(Boolean).map(j=>({id:j.id,rev:j.rev}));await api('/api/jobs/bulk',{items,values:{[field]:value}});selected.clear();await refresh();toast('Jobs updated');}
function imports(){return `${hero()}<div class="workspace"><div class="cards"><section class="job-card panel"><h3>CSV / XLSX import</h3><p class="card-desc">Upload one CSV or a workbook with a Jobs sheet. Existing application status, notes, contact, dates and pins are retained.</p><input id="jt-file" type="file" accept=".csv,.tsv,.xlsx" ${saving?'disabled':''}><small>${batch?.name?esc(batch.name):'No file selected'}${batch?.reading?' · Reading…':''}</small><div class="card-bottom"><div class="actions"><button class="button ghost small" data-jt-preview ${batch?.files&&!saving?'':'disabled'}>Preview</button><button class="button primary small" data-jt-apply ${batch?.token&&!saving?'':'disabled'}>Apply</button></div><div class="actions"><a class="button ghost small" href="/api/jobs/export">Export CSV</a><a class="button ghost small" href="/api/jobs/export?safe=1">Spreadsheet-safe CSV</a></div></div><div id="jt-report">${batch?.error?`<p class="error" role="alert">${esc(batch.error)}</p>`:''}${batch?.report?report(batch.report):''}</div></section><section class="job-card panel"><h3>Import history</h3>${table(['Date','Actor','Inserted','Updated','Unchanged'],history.map(r=>[esc(r.at),esc(r.actor),esc(r.summary.inserted??'—'),esc(r.summary.updated??'—'),esc(r.summary.unchanged??'—')]))}</section></div></div>`;}
function report(r){return `<div class="report"><div class="report-counts"><span>NEW +${r.inserted}</span><span>UPDATE ~${r.updated}</span><span>SAME =${r.unchanged}</span></div><p>${r.committed?'Import completed.':'Preview — data unchanged.'}</p></div>`;}
async function readFile(f){
  if(saving)return;
  const generation=++fileGeneration;
  batch=f?{name:f.name,reading:true}:null;renderView();
  if(!f)return;
  try{
    if(!f.size)throw Error('File is empty.');
    if(f.size>8*1024*1024)throw Error('File exceeds 8 MiB.');
    const bytes=new Uint8Array(await f.arrayBuffer());
    if(generation!==fileGeneration||page!=='imports')return;
    const parts=[];for(let i=0;i<bytes.length;i+=32768)parts.push(String.fromCharCode(...bytes.subarray(i,i+32768)));
    batch={name:f.name,files:[{name:f.name.toLowerCase().endsWith('.xlsx')?'jobs.xlsx':'jobs.csv',data:btoa(parts.join(''))}]};
  }catch(e){
    if(generation!==fileGeneration||page!=='imports')return;
    batch={name:f.name,error:e.message};
  }
  renderView();
}
async function runImport(apply){
  if(!batch?.files||saving||(apply&&!batch.token))return;
  const current=batch;
  saving=true;batch={name:current.name,files:current.files};renderView();
  let result;
  try{
    result=await api('/api/import/'+(apply?'apply':'preview'),{files:current.files,...(apply?{preview_token:current.token}:{})});
    batch=apply?{name:current.name,report:result}:{...batch,token:result.preview_token,report:result};
  }catch(e){
    batch={...batch,error:e.message};
  }finally{
    saving=false;
    if(page==='imports')renderView();
  }
  if(!apply||!result?.committed)return;
  try{
    await load();
    if(page==='imports'&&batch?.report===result)await enterPage('dashboard');
    toast(`Imported ${result.inserted}; updated ${result.updated}`);
  }catch(e){
    toast('Import saved. Refresh to reload the registry.');
  }
}
function bind(){
  const search=$('#jt-search');if(search)search.oninput=e=>{filters.search=e.target.value;let p=e.target.selectionStart;renderView();$('#jt-search').focus();$('#jt-search').setSelectionRange(p,p)};
  for(const [id,key] of [['jt-direction','direction'],['jt-filter','status'],['jt-sort','sort'],['jt-pinned','pinned']]){let el=$('#'+id);if(el)el.onchange=e=>{filters[key]=key==='pinned'?e.target.checked:e.target.value;renderView()}};
  let f=$('#jt-file');if(f)f.onchange=e=>readFile(e.target.files[0]);
  let all=$('#jt-all');if(all)all.onchange=e=>{for(const j of rows())e.target.checked?selected.add(j.id):selected.delete(j.id);renderView()};
  for(const [id,k] of [['jt-bulk-queue','queue'],['jt-bulk-status','status']]){let el=$('#'+id);if(el)el.onchange=e=>bulk(k,e.target.value).catch(err=>toast(err.message))}
  document.querySelectorAll('[data-jt-select]').forEach(el=>el.onchange=()=>{el.checked?selected.add(el.dataset.jtSelect):selected.delete(el.dataset.jtSelect);renderView()});
  document.querySelectorAll('[data-jt-status]').forEach(el=>el.onchange=()=>save(find(el.dataset.jtStatus),{status:el.value}).catch(err=>{toast(err.message);renderView()}));
}
Object.assign(NEON_UI,{nav:role=>['dashboard','targets','practice','check','pipeline','due','archive',...(role!=='viewer'?['imports']:[]),...(role==='admin'?['audit']:[])],views:()=>({dashboard:jobs,targets:jobs,practice:jobs,check:jobs,pipeline:jobs,due:jobs,archive:jobs,imports}),tools:()=>canWrite()&&page!=='imports'?'<button class="button primary" data-jt-new>+ Job</button>':'' ,bind,enter:async p=>{selected.clear();filters={direction:'',status:'',sort:'priority',pinned:false,search:''};view=p==='pipeline'?'board':'list';fileGeneration++;if(p==='imports'){batch=null;history=(await api('/api/import')).history}},action:async d=>{if('jtNew'in d)edit(null);else if(d.jtDetail)await detail(find(d.jtDetail));else if(d.jtEdit)edit(find(d.jtEdit));else if(d.jtTrack)edit(find(d.jtTrack),true);else if(d.jtPin){let j=find(d.jtPin);await save(j,{pinned:j.pinned?0:1})}else if(d.jtView){view=d.jtView;renderView()}else if('jtClear'in d){selected.clear();renderView()}else if('jtPreview'in d)await runImport(false);else if('jtApply'in d)await runImport(true)}});
function brand(){document.querySelectorAll('#root .brand:not([data-jt-brand])').forEach(el=>{el.dataset.jtBrand='1';el.innerHTML='<div class="jt-brand-top"><span class="jt-mark" aria-hidden="true">N<span>/</span></span><span class="jt-wordmark"><strong>NEON<span>//</span></strong><small>JOB TRACKER</small></span></div>';const org=el.nextElementSibling;if(org?.matches('small')&&org.textContent.trim()===NEON_UI.title)org.classList.add('jt-redundant-org');});}
new MutationObserver(brand).observe(document.getElementById('root'),{childList:true,subtree:true});
brand();
document.querySelector('link[rel="icon"]').href='/tracker-icon.svg';
})();

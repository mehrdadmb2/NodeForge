/*
 * NodeForge static runtime for GitHub Pages.
 * Processing runs in nodeforge-worker.js; GitHub writes are performed through
 * GitHub's official Contents API from the user's browser. No server secret exists.
 */
(() => {
  'use strict';
  const STORAGE_KEY = 'nodeforge.pages.settings.v1';
  const TOKEN_KEY = 'nodeforge.pages.github-token.v1';
  const DEFAULTS = {
    prefix:'Node-', start_num:0, timestamp_enabled:false, timestamp_format:'%Y%m%d_%H%M%S',
    flag_enabled:false, unknown_flag_enabled:false, preserve_country:true, country_position:'prefix',
    theme:'midnight', language:'fa', max_threads:8, remove_duplicates:true, sort_by:'none',
    filter_protocol:'', github_token:'', github_repo:'mehrdadmb2/V2ray_Sub', github_path:'Mix.txt',
    github_branch:'main', upload_mode:'replace', remember_token:false, geo_cache_days:30
  };
  const safeStorage = {
    get(key) { try { return localStorage.getItem(key); } catch (_) { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); return true; } catch (_) { return false; } },
    remove(key) { try { localStorage.removeItem(key); } catch (_) {} }
  };
  function readSettings() {
    let saved={}; try { saved=JSON.parse(safeStorage.get(STORAGE_KEY)||'{}')||{}; } catch (_) {}
    const token=safeStorage.get(TOKEN_KEY)||'';
    return { ...DEFAULTS, ...saved, github_token: saved.remember_token ? token : '', remember_token:!!saved.remember_token };
  }
  let settings = readSettings();
  let sessionToken = settings.github_token || '';
  let output = '';
  let outputRevision = 0;
  let rows = [];
  let logs = [];
  let geoCache = {};
  let worker = null;
  let startedAt = 0;
  let job = emptyJob();
  function emptyStats(total=0) {
    return { total, renamed:0, failed:0, duplicates:0, unknown:0, invalid:0, protocols:{}, countries:{}, scenarios:{}, geo_enabled:false, geo_resolved:0, geo_unknown:0, geo_skipped:0, country_preserved:0 };
  }
  function emptyJob() {
    return { running:false, paused:false, cancelled:false, phase:'idle', progress:0, processed:0, total:0, rate:0, elapsed:0, message:'موتور مرورگر آماده است', output:'', results:[], output_revision:outputRevision, output_length:0, result_count:0, stats:emptyStats(), error:'' };
  }
  function log(level, message) {
    const line={ time:new Date().toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit',second:'2-digit'}), level, message:String(message).slice(0,600) };
    logs.unshift(line); if(logs.length>120) logs.length=120;
  }
  function publicSettings(value=settings) {
    const clone={...value};
    if (!clone.remember_token) clone.github_token='';
    return clone;
  }
  function snapshot() {
    const copy={...job};
    delete copy.output; delete copy.results;
    copy.output_revision=outputRevision; copy.output_length=output.length; copy.result_count=rows.length;
    copy.stats={...job.stats};
    return copy;
  }
  function apiError(message) { const e=new Error(message); e.isNodeForgeApiError=true; return e; }
  function ok(data={}) { return {ok:true,...data}; }
  function fail(error) { throw apiError(String(error?.message||error||'درخواست ناموفق بود.')); }
  function workerUrl() { return window.NODEFORGE_WORKER_URL || './nodeforge-worker.js'; }
  function startProcessing(input, options) {
    if (job.running) throw apiError('یک پردازش دیگر در حال اجراست.');
    if (typeof input!=='string' || !input.trim()) throw apiError('ورودی خالی است.');
    if (worker) { try { worker.terminate(); } catch (_) {} worker=null; }
    rows=[]; output=''; outputRevision++; startedAt=Date.now();
    job={...emptyJob(),running:true,phase:'starting',progress:1,total:0,started_at:startedAt/1000,finished_at:null,message:'در حال آماده‌سازی موتور پردازش…',stats:emptyStats()};
    try { worker=new Worker(workerUrl()); }
    catch (error) { job.running=false; job.phase='error'; throw apiError(`موتور پردازش مرورگر اجرا نشد: ${error.message}`); }
    worker.onmessage=(event)=>{
      const data=event.data||{};
      if(data.type==='progress') {
        job={...job,...data,running:true,elapsed:(Date.now()-startedAt)/1000,rate:data.processed?Math.round(data.processed/Math.max(.001,(Date.now()-startedAt)/1000)*100)/100:0};
        delete job.type;
      } else if(data.type==='cache') {
        geoCache=data.geoCache||geoCache;
        safeStorage.set('nodeforge.pages.geo-cache.v1',JSON.stringify(geoCache));
      } else if(data.type==='done') {
        rows=Array.isArray(data.rows)?data.rows:[]; output=String(data.output||''); outputRevision++;
        job={...job,running:false,paused:false,cancelled:!!data.cancelled,phase:'finished',progress:data.cancelled?Number(job.progress||0):100,processed:Number(job.processed||0),total:rows.filter(x=>x.status!=='duplicate').length,finished_at:Date.now()/1000,message:data.message||'پردازش پایان یافت.',elapsed:Number(data.elapsed||Date.now()-startedAt)/1000,stats:data.stats||emptyStats(rows.length),output_length:output.length,result_count:rows.length,error:''};
        log(data.cancelled?'warning':'info',`${data.message||'پردازش پایان یافت.'} · ${job.stats.renamed||0} نام‌گذاری موفق`);
        if(worker) { worker.terminate(); worker=null; }
      } else if(data.type==='failed') {
        job={...job,running:false,phase:'error',finished_at:Date.now()/1000,error:data.message||'خطای داخلی موتور',message:data.message||'خطای پردازش'};
        log('error',job.message); if(worker) { worker.terminate(); worker=null; }
      }
    };
    worker.onerror=(event)=>{ job={...job,running:false,phase:'error',finished_at:Date.now()/1000,error:event.message||'Worker error',message:`خطای موتور مرورگر: ${event.message||'Worker error'}`}; log('error',job.message); if(worker){worker.terminate();worker=null;} };
    const cached=geoCache;
    worker.postMessage({type:'start',input,options,geoCache:cached,startedAt});
    log('info',`پردازش ${input.split(/\r?\n/).length.toLocaleString('fa-IR')} خط ورودی شروع شد.`);
    return `پردازش در مرورگر شروع شد؛ تب را تا پایان عملیات باز نگه دار.`;
  }
  function csvEscape(v) { const s=String(v??''); return /[",\r\n]/.test(s)?`"${s.replace(/"/g,'""')}"`:s; }
  function makeCsv() {
    const keys=['index','protocol','old_name','new_name','host','country_code','flag','status','error','original','renamed'];
    const output=[keys.join(',')];
    for(const row of rows) output.push(keys.map(k=>csvEscape(row[k])).join(','));
    return '\ufeff'+output.join('\r\n');
  }
  function getPageResults(url) {
    const p=new URL(url,location.href); const page=Math.max(1,Number(p.searchParams.get('page')||1));
    const size=Math.max(1,Math.min(200,Number(p.searchParams.get('page_size')||100)));
    const q=(p.searchParams.get('q')||'').trim().toLowerCase(); const status=(p.searchParams.get('status')||'').trim().toLowerCase();
    const fields=['protocol','transport','security','flow','scenario','old_name','new_name','host','country_code','flag','status','error','original'];
    const filtered=rows.filter(row=>(!status||String(row.status||'').toLowerCase()===status)&&(!q||fields.some(k=>String(row[k]??'').toLowerCase().includes(q))));
    const total=filtered.length; return {results:filtered.slice((page-1)*size,page*size),total,page,page_size:size,pages:Math.max(1,Math.ceil(total/size))};
  }
  function validateRepo(repo) {
    const value=String(repo||'').trim().replace(/^\/+|\/+$/g,'');
    if(!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(value)) throw apiError('نام مخزن باید به شکل owner/repo باشد.');
    return value;
  }
  function validatePath(path) {
    const value=String(path||'').trim().replace(/^\/+|\/+$/g,'');
    if(!value || value.split('/').some(s=>!s||s==='.'||s==='..')) throw apiError('مسیر فایل مقصد معتبر نیست.');
    if(value.length>240) throw apiError('مسیر فایل بیش از حد طولانی است.');
    return value;
  }
  function encodePath(path) { return path.split('/').map(encodeURIComponent).join('/'); }
  function tokenFrom(settingsArg={}) {
    const entered=String(settingsArg.github_token||'').trim();
    if(entered) { sessionToken=entered; return entered; }
    return sessionToken || (settings.remember_token?safeStorage.get(TOKEN_KEY)||'':'');
  }
  function ghHeaders(token, accept='application/vnd.github+json') {
    const headers={'Accept':accept,'X-GitHub-Api-Version':'2022-11-28'};
    if(token) headers.Authorization=`Bearer ${token}`;
    return headers;
  }
  async function ghRequest(method, url, token, body, accept) {
    let response;
    try {
      response=await fetch(url,{method,headers:{...ghHeaders(token,accept),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,cache:'no-store',signal:AbortSignal.timeout(method==='PUT'?35000:18000)});
    } catch(error) {
      if(error.name==='TimeoutError') throw apiError('ارتباط با GitHub بیش از زمان مجاز طول کشید. وضعیت Commit را در مخزن بررسی کن و سپس دوباره اقدام کن.');
      throw apiError(`ارتباط مستقیم با GitHub برقرار نشد (شبکه یا CORS): ${error.message||error}`);
    }
    const rawMode=!!(accept && accept.includes('application/vnd.github.raw'));
    const responseLimit=rawMode?8*1024*1024+1:12*1024*1024;
    const declaredLength=Number(response.headers.get('content-length')||0);
    if(declaredLength>responseLimit) throw apiError('پاسخ GitHub از سقف امن خواندن فایل بزرگ‌تر است؛ فایل مقصد را کوچک‌تر یا به چند فایل تقسیم کن.');
    const text=await response.text();
    if(new TextEncoder().encode(text).length>responseLimit) throw apiError('پاسخ GitHub از سقف امن خواندن فایل بزرگ‌تر است؛ از ادامه عملیات خودداری شد.');
    let data={};
    if(rawMode && !(response.headers.get('content-type')||'').toLowerCase().includes('json')) data=text;
    else { try { data=text?JSON.parse(text):{}; } catch (_) { data={message:text.slice(0,500)}; } }
    if(!response.ok) {
      const detail=String(data.message||`HTTP ${response.status}`);
      if(response.status===401) throw apiError(`GitHub احراز هویت را رد کرد (401): ${detail}. توکن منقضی/باطل است یا مجوز لازم ندارد؛ یک Fine-grained PAT با دسترسی Contents: Read and write و Metadata: Read بساز.`);
      if(response.status===403) {
        const rate=response.headers.get('x-ratelimit-remaining');
        throw apiError(`GitHub دسترسی را ممنوع کرد (403): ${detail}${rate==='0'?' · محدودیت نرخ درخواست پر شده است.':''}. دسترسی مخزن و مجوز Contents: Read and write را بررسی کن.`);
      }
      if(response.status===404) throw apiError(`GitHub مورد درخواستی را پیدا نکرد (404). مخزن، شاخه، مسیر فایل و دسترسی توکن را بررسی کن. برای مخزن خصوصی، 404 می‌تواند به معنی نداشتن دسترسی باشد.`);
      if(response.status===409||response.status===422) throw apiError(`GitHub تغییر را نپذیرفت (${response.status}): ${detail}. احتمالاً SHA فایل تغییر کرده، محدودیت branch protection فعال است یا payload معتبر نیست.`);
      throw apiError(`GitHub API خطای ${response.status} برگرداند: ${detail}`);
    }
    return {data,response};
  }
  function decodeBase64Utf8(value) {
    const clean=String(value||'').replace(/\s/g,''); const raw=atob(clean); const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0)); return new TextDecoder('utf-8',{fatal:false}).decode(bytes).replace(/^\uFEFF/,'');
  }
  function encodeBase64Utf8(value) {
    const bytes=new TextEncoder().encode(String(value)); let binary='';
    for(let i=0;i<bytes.length;i+=0x8000) binary+=String.fromCharCode(...bytes.subarray(i,i+0x8000));
    return btoa(binary);
  }
  async function readExistingFile(repo, path, branch, token) {
    const url=`https://api.github.com/repos/${repo}/contents/${encodePath(path)}?ref=${encodeURIComponent(branch)}`;
    try {
      const {data}=await ghRequest('GET',url,token);
      if(!data || !/^[a-f0-9]{40}$/i.test(String(data.sha||''))) throw apiError('GitHub فایل مقصد را بدون Blob SHA معتبر برگرداند؛ از ادامه عملیات برای جلوگیری از بازنویسی ناخواسته خودداری شد.');
      let content='';
      if(data.encoding==='base64' && data.content) content=decodeBase64Utf8(data.content);
      else if(data.sha) {
        const rawUrl=`https://api.github.com/repos/${repo}/git/blobs/${encodeURIComponent(data.sha)}`;
        const raw=await ghRequest('GET',rawUrl,token,undefined,'application/vnd.github.raw+json');
        content=typeof raw.data==='string' ? raw.data : (raw.data?.encoding==='base64' ? decodeBase64Utf8(raw.data.content) : '');
        if(typeof raw.data!=='string' && !raw.data?.encoding) throw apiError('GitHub محتوای خام Blob را برنگرداند؛ از ادامه Append/Prepend خودداری شد.');
      }
      return {exists:true,sha:data.sha,content,html_url:data.html_url||''};
    } catch(error) {
      if(String(error.message||'').includes('(404)') || String(error.message||'').includes('پیدا نکرد')) return {exists:false,sha:'',content:''};
      throw error;
    }
  }
  async function testGitHub(settingsArg={}) {
    const repo=validateRepo(settingsArg.github_repo||settings.github_repo); const branch=String(settingsArg.github_branch||settings.github_branch||'main').trim();
    const path=String(settingsArg.github_path||settings.github_path||'').trim(); const token=tokenFrom(settingsArg);
    if(!branch) throw apiError('نام شاخه وارد نشده است.');
    if(token) await ghRequest('GET','https://api.github.com/user',token);
    const repoResult=await ghRequest('GET',`https://api.github.com/repos/${repo}`,token);
    await ghRequest('GET',`https://api.github.com/repos/${repo}/branches/${encodeURIComponent(branch)}`,token);
    let fileMessage='';
    if(path) {
      validatePath(path);
      try { await ghRequest('GET',`https://api.github.com/repos/${repo}/contents/${encodePath(path)}?ref=${encodeURIComponent(branch)}`,token); fileMessage='فایل مقصد موجود و قابل‌خواندن است.'; }
      catch(error) { if(String(error.message||'').includes('پیدا نکرد')) fileMessage='فایل مقصد هنوز وجود ندارد و هنگام انتشار ساخته می‌شود.'; else throw error; }
    }
    const push=repoResult.data.permissions?.push;
    if(token && push===false) throw apiError('توکن به مخزن دسترسی نوشتن ندارد (permissions.push=false). مجوز Contents: Read and write را بررسی کن.');
    const visibility=repoResult.data.private?'خصوصی':'عمومی';
    return `اتصال تأیید شد: ${repo} · ${visibility} · شاخه ${branch}. ${fileMessage}${token?' توکن احراز هویت شد.':' برای انتشار، توکن لازم است.'}`;
  }
  async function uploadGitHub(settingsArg={}, content='') {
    const repo=validateRepo(settingsArg.github_repo||settings.github_repo); const path=validatePath(settingsArg.github_path||settings.github_path);
    const branch=String(settingsArg.github_branch||settings.github_branch||'main').trim(); const mode=String(settingsArg.upload_mode||settings.upload_mode||'replace');
    const token=tokenFrom(settingsArg); const body=String(content||'');
    if(!token) throw apiError('توکن GitHub وارد نشده است. از Fine-grained PAT با مجوز Contents: Read and write استفاده کن.');
    if(!branch) throw apiError('نام شاخه وارد نشده است.');
    if(!body.trim()) throw apiError('خروجی خالی است و چیزی برای انتشار وجود ندارد.');
    if(!['replace','prepend','append'].includes(mode)) throw apiError('حالت انتشار معتبر نیست.');
    if(new TextEncoder().encode(body).length>8*1024*1024) throw apiError('خروجی بیش از ۸ مگابایت است؛ برای جلوگیری از خطای API آن را به چند فایل تقسیم کن.');
    // Validate token, repository and branch independently before attempting a write.
    await ghRequest('GET','https://api.github.com/user',token);
    const repoResult=await ghRequest('GET',`https://api.github.com/repos/${repo}`,token);
    const branchInfo=await ghRequest('GET',`https://api.github.com/repos/${repo}/branches/${encodeURIComponent(branch)}`,token);
    if(repoResult.data.permissions?.push===false) throw apiError('این حساب اجازه Push به مخزن را ندارد. مجوز Contents: Read and write را به توکن بده.');
    const existing=await readExistingFile(repo,path,branch,token);
    let finalContent=body;
    if(mode==='append') finalContent=existing.content.trimEnd()+(existing.content.trim()&&body.trim()?'\n':'')+body.replace(/^\n+/, '');
    if(mode==='prepend') finalContent=body.trimEnd()+(existing.content.trim()&&body.trim()?'\n':'')+existing.content.replace(/^\n+/, '');
    if(new TextEncoder().encode(finalContent).length>8*1024*1024) throw apiError('حجم فایل نهایی پس از Append/Prepend از ۸ مگابایت بیشتر می‌شود؛ مقصد را به چند فایل تقسیم کن.');
    const apiUrl=`https://api.github.com/repos/${repo}/contents/${encodePath(path)}`;
    const payload={message:`Update configs via NodeForge ${window.NODEFORGE_VERSION||'6.1.0'}`,content:encodeBase64Utf8(finalContent),branch};
    if(existing.exists) payload.sha=existing.sha;
    const put=await ghRequest('PUT',apiUrl,token,payload);
    const commitSha=String(put.data.commit?.sha||''); const contentSha=String(put.data.content?.sha||'');
    if(![200,201].includes(put.response.status) || !/^[a-f0-9]{40}$/i.test(commitSha) || !/^[a-f0-9]{40}$/i.test(contentSha)) {
      throw apiError('GitHub پاسخ PUT را موفق اعلام نکرد؛ شناسه Commit/Blob معتبر دریافت نشد. هیچ پیام موفقیتی نمایش داده نشد.');
    }
    // Read-after-write verification: a successful HTTP response alone is not enough.
    const verify=await ghRequest('GET',`${apiUrl}?ref=${encodeURIComponent(branch)}`,token);
    if(String(verify.data.sha||'')!==contentSha) {
      throw apiError(`Commit ساخته شد (${commitSha.slice(0,7)}) اما SHA فایل مقصد با پاسخ PUT یکسان نیست. انتشار را در GitHub بررسی کن؛ برای جلوگیری از تکرار ناخواسته Append دوباره کلیک نکن.`);
    }
    if(String(verify.data.path||'')!==path) throw apiError(`Commit ساخته شد اما مسیر فایل تأیید نشد: ${verify.data.path||'نامشخص'}.`);
    const commitUrl=put.data.commit?.html_url||`https://github.com/${repo}/commit/${commitSha}`;
    return `انتشار و تأیید نهایی شد · ${repo}/${path} · شاخه ${branch} · Commit ${commitSha.slice(0,7)} · ${commitUrl}`;
  }
  async function api(path, payload) {
    const method=payload===undefined?'GET':'POST';
    if(path.startsWith('/api/state')) return ok({job:snapshot(),settings:publicSettings()});
    if(path.startsWith('/api/settings')) return ok({settings:publicSettings()});
    if(path.startsWith('/api/output')) return ok({revision:outputRevision,output});
    if(path.startsWith('/api/results')) return ok(getPageResults(path));
    if(path.startsWith('/api/logs')) return ok({logs:{activity:logs,disk:logs.map(x=>`${x.time} | ${x.level.toUpperCase()} | ${x.message}`)}});
    if(path.startsWith('/api/export-results.csv')) return ok({csv:makeCsv()});
    if(path==='/api/process' && method==='POST') { const message=startProcessing(payload.input,payload.options||settings); return ok({message}); }
    if(path==='/api/control' && method==='POST') {
      if(!job.running || !worker) throw apiError('پردازش فعالی برای کنترل وجود ندارد.');
      const action=String(payload.action||'');
      if(action==='pause') {worker.postMessage({type:'pause'});job.paused=true;job.message='پردازش متوقف شده است؛ برای ادامه Resume را بزن.';}
      else if(action==='resume') {worker.postMessage({type:'resume'});job.paused=false;job.message='ادامه پردازش…';}
      else if(action==='cancel') {worker.postMessage({type:'cancel'});job.message='درخواست توقف ارسال شد…';}
      else throw apiError('فرمان کنترل ناشناخته است.');
      return ok({message:job.message});
    }
    if(path==='/api/save-settings' && method==='POST') {
      const incoming=payload.settings||{}; sessionToken=String(incoming.github_token||'').trim()||sessionToken;
      settings={...settings,...incoming,github_token:'',remember_token:!!incoming.remember_token};
      const persist={...settings}; delete persist.github_token;
      safeStorage.set(STORAGE_KEY,JSON.stringify(persist));
      if(settings.remember_token && sessionToken) { settings.github_token=sessionToken; safeStorage.set(TOKEN_KEY,sessionToken); }
      else { settings.github_token=''; safeStorage.remove(TOKEN_KEY); }
      return ok({message:'تنظیمات در همین مرورگر ذخیره شد.',settings:publicSettings()});
    }
    if(path==='/api/clear-cache' && method==='POST') { geoCache={};safeStorage.remove('nodeforge.pages.geo-cache.v1');return ok({message:'کش محلی GeoIP پاک شد.'}); }
    if(path==='/api/fetch' && method==='POST') {
      const url=String(payload.url||'').trim(); let u; try{u=new URL(url);}catch(_){throw apiError('آدرس سابسکریپشن معتبر نیست.');}
      if(!['http:','https:'].includes(u.protocol)||u.username||u.password) throw apiError('آدرس باید HTTP/HTTPS باشد و نباید شامل credential شود.');
      let response; try{response=await fetch(url,{headers:{Accept:'text/plain, */*'},cache:'no-store',signal:AbortSignal.timeout(20000)});}catch(error){throw apiError(`دریافت مستقیم ناموفق بود؛ احتمالاً سرور CORS را محدود کرده است. فایل را دانلود و با دکمه بارگذاری فایل وارد کن. (${error.message})`);}
      if(!response.ok) throw apiError(`سرور سابسکریپشن HTTP ${response.status} برگرداند.`);
      const text=await response.text(); if(new TextEncoder().encode(text).length>8*1024*1024) throw apiError('حجم سابسکریپشن از ۸ مگابایت بیشتر است.');
      return ok({text,lines:text.split(/\r?\n/).filter(Boolean).length});
    }
    if(path==='/api/test-github' && method==='POST') { const message=await testGitHub(payload.settings||{}); log('info',message); return ok({message}); }
    if(path==='/api/upload-github' && method==='POST') { const message=await uploadGitHub(payload.settings||{},payload.content||''); log('info',message); return ok({message}); }
    throw apiError(`مسیر API مرورگر شناخته نشد: ${path}`);
  }
  const cached=safeStorage.get('nodeforge.pages.geo-cache.v1'); if(cached){try{geoCache=JSON.parse(cached)||{};}catch(_){}}
  window.NodeForgeStatic={api, get staticMode(){return true;}, get job(){return snapshot();}, get output(){return output;}, get settings(){return publicSettings();}};
})();

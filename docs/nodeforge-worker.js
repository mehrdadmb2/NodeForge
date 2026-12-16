/* NodeForge browser processing engine. Runs off the UI thread on GitHub Pages. */
'use strict';

const UNKNOWN_FLAG = '🏴\u200d☠️';
const LABELS = {
  vmess:'VMess', vless:'VLESS', trojan:'Trojan', 'trojan-go':'Trojan-Go', ss:'Shadowsocks', shadowsocks:'Shadowsocks', ssr:'ShadowsocksR',
  socks:'SOCKS', socks4:'SOCKS4', socks4a:'SOCKS4a', socks5:'SOCKS5', socks5h:'SOCKS5', 'socks5+tls':'SOCKS5 over TLS', 'socks5+udp':'SOCKS5 UDP',
  http:'HTTP Proxy', https:'HTTPS Proxy', httpconnect:'HTTP CONNECT', ssh:'SSH', wireguard:'WireGuard', wg:'WireGuard', hysteria:'Hysteria', hysteria2:'Hysteria2',
  hy2:'Hysteria2', tuic:'TUIC', anytls:'AnyTLS', shadowtls:'ShadowTLS', snell:'Snell', mieru:'Mieru', brook:'Brook', naive:'NaiveProxy', 'naive+https':'NaiveProxy',
  juicity:'Juicity', outline:'Outline', socks5s:'SOCKS5 over TLS', 'socks5-over-tls':'SOCKS5 over TLS'
};
const TRANSPORT = {tcp:'TCP',raw:'TCP',ws:'WebSocket',websocket:'WebSocket',grpc:'gRPC',xhttp:'XHTTP',splithttp:'XHTTP','split-http':'XHTTP',httpupgrade:'HTTP Upgrade',http_upgrade:'HTTP Upgrade',http:'HTTP',h2:'HTTP/2',http2:'HTTP/2',kcp:'mKCP',mkcp:'mKCP',quic:'QUIC',hysteria:'Hysteria',udp:'UDP',tuic:'QUIC','':'TCP'};
const SECURITY = {tls:'TLS',reality:'REALITY',none:'None',encrypted:'Encrypted',ssh:'SSH',wireguard:'WireGuard','':'Unspecified',xtls:'XTLS',tls13:'TLS 1.3'};
const VALID_SCHEME = /^[a-z][a-z0-9+.-]*:\/\//i;
const ISO_CODES = new Set('AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS JE JM JO KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split(' '));
const LINK_RE = /[a-z][a-z0-9+.-]*:\/\/[^\s<>"'`]+/ig;
let countryNames = {};
let countryNameKeys = [];
let countryNamePattern = null;
let paused = false;
let cancelled = false;
let pauseWaiters = [];

function post(type, data={}) { self.postMessage({ type, ...data }); }
function b64decode(value) {
  try {
    const clean = String(value).trim().replace(/-/g,'+').replace(/_/g,'/');
    const raw = atob(clean + '='.repeat((4-clean.length%4)%4));
    const bytes = Uint8Array.from(raw, c => c.charCodeAt(0));
    return new TextDecoder('utf-8', { fatal:false }).decode(bytes).replace(/^\uFEFF/, '');
  } catch (_) { return ''; }
}
function b64encode(value) {
  const bytes = new TextEncoder().encode(String(value));
  let binary = '';
  const chunk = 0x8000;
  for (let i=0;i<bytes.length;i+=chunk) binary += String.fromCharCode(...bytes.subarray(i, i+chunk));
  return btoa(binary);
}
function normalizeText(text) {
  let value = String(text || '').replace(/^\uFEFF/, '').replace(/\r\n?/g,'\n');
  if (value.includes('://')) return value;
  const compact = value.replace(/\s+/g,'');
  if (compact.length >= 16 && /^[A-Za-z0-9_+/=-]+$/.test(compact)) {
    const decoded = b64decode(compact);
    if (/[a-z][a-z0-9+.-]*:\/\//i.test(decoded)) return decoded.replace(/\r\n?/g,'\n');
  }
  return value;
}
function extractLinks(text) {
  const normalized = normalizeText(text);
  const candidates = [];
  let invalid = 0;
  for (const raw of normalized.split('\n')) {
    const line = raw.trim().replace(/^\uFEFF/, '');
    if (!line || line.startsWith('#') || line.startsWith(';') || line.startsWith('//')) continue;
    if (line.length > 20000) { invalid++; continue; }
    const matches = line.match(LINK_RE) || [];
    if (!matches.length) { invalid++; continue; }
    for (let match of matches) {
      match = match.replace(/^[`'"<>]+|[`'"<>]+$/g,'').replace(/[),;،]+$/g,'');
      if (VALID_SCHEME.test(match)) candidates.push(match);
    }
  }
  if (candidates.length > 50000) throw new Error('حداکثر ۵۰٬۰۰۰ کانفیگ در هر اجرا پشتیبانی می‌شود.');
  return { candidates, invalid };
}
function vmess(link) {
  if (!/^vmess:\/\//i.test(link)) return null;
  const payload = b64decode(link.slice(8).split('#')[0]);
  try { const obj = JSON.parse(payload); return obj && typeof obj === 'object' && !Array.isArray(obj) ? obj : null; }
  catch (_) { return null; }
}
function decodeSsr(link) {
  if (!/^ssr:\/\//i.test(link)) return null;
  const raw = b64decode(link.slice(6).split('#')[0]);
  if (!raw) return null;
  const [authority, queryText=''] = raw.split('/?',2);
  const fields = authority.split(':');
  if (fields.length < 6) return null;
  const params = {};
  for (const [k,v] of new URLSearchParams(queryText)) params[k] = v;
  return { host:fields[0], port:fields[1], protocol:fields[2], method:fields[3], obfs:fields[4], password:b64decode(fields.slice(5).join(':')), params };
}
function protocol(link) {
  const scheme = (link.split(':',1)[0] || '').toLowerCase();
  return LABELS[scheme] || (scheme ? `Other (${scheme.toUpperCase()})` : 'Other');
}
function uri(link) { try { return new URL(link); } catch (_) { return null; } }
function hostOf(link) {
  if (/^vmess:\/\//i.test(link)) { const v=vmess(link); return String(v?.add || v?.server || v?.address || ''); }
  if (/^ssr:\/\//i.test(link)) return decodeSsr(link)?.host || '';
  if (/^ss:\/\//i.test(link)) {
    const u=uri(link);
    if (u && !u.username && !u.password && !link.slice(5).split('#')[0].split('?')[0].includes('@')) {
      const decoded=b64decode(link.slice(5).split('#')[0].split('?')[0].split(':')[0]);
      const at=decoded.lastIndexOf('@');
      if (at>=0) { const x=uri('http://'+decoded.slice(at+1)); if (x?.hostname) return x.hostname; }
    }
  }
  const u=uri(link);
  return u?.hostname || '';
}
function oldName(link) {
  if (/^vmess:\/\//i.test(link)) return String(vmess(link)?.ps || '');
  if (/^ssr:\/\//i.test(link)) {
    const p=decodeSsr(link)?.params?.remarks || '';
    return b64decode(p) || decodeURIComponentSafe(p);
  }
  const u=uri(link); return u ? decodeURIComponentSafe(u.hash.replace(/^#/,'').replace(/\+/g,'%2B')) : '';
}
function decodeURIComponentSafe(v) { try { return decodeURIComponent(v); } catch (_) { return String(v||''); } }
function rename(link, name) {
  if (/^vmess:\/\//i.test(link)) {
    const v=vmess(link); if (!v) throw new Error('VMess JSON/Base64 معتبر نیست.');
    v.ps=name; return 'vmess://' + b64encode(JSON.stringify(v));
  }
  if (/^ssr:\/\//i.test(link)) {
    const raw=b64decode(link.slice(6).split('#')[0]); if (!raw) throw new Error('ShadowsocksR Base64 معتبر نیست.');
    const parts=raw.split('/?',2); const params=new URLSearchParams(parts[1]||''); params.delete('remarks');
    params.append('remarks', btoa(unescape(encodeURIComponent(name))).replace(/=+$/,''));
    return 'ssr://' + b64encode(parts[0]+'/?'+params.toString()).replace(/=+$/,'').replace(/\+/g,'-').replace(/\//g,'_');
  }
  if (!VALID_SCHEME.test(link)) throw new Error('پروتکل لینک مشخص نیست.');
  return link.split('#',1)[0] + '#' + encodeURIComponent(name);
}
function countryFlag(code) {
  code=String(code||'').trim().toUpperCase();
  if (code.length!==2 || !ISO_CODES.has(code)) return '';
  return String.fromCodePoint(code.charCodeAt(0)+127397, code.charCodeAt(1)+127397);
}
function explicitFlag(name) {
  if (!name) return '';
  if (name.includes(UNKNOWN_FLAG)) return UNKNOWN_FLAG;
  const emoji=name.match(/[\u{1F1E6}-\u{1F1FF}]{2}/u); if (emoji) return emoji[0];
  const match=countryNamePattern?.exec(name);
  if (match) return countryFlag(countryNames[match[1].toLocaleLowerCase()]);
  for (const m of name.matchAll(/(?<![A-Za-z0-9_-])[A-Z]{2}(?![A-Za-z0-9_-])/g)) if (m[0]!=='ID') { const f=countryFlag(m[0]); if (f) return f; }
  return '';
}
function parseMeta(link) {
  const scheme=(link.split(':',1)[0]||'').toLowerCase();
  const v=scheme==='vmess'?vmess(link):null;
  const u=uri(link);
  const q=u?.searchParams || new URLSearchParams();
  const first=(...keys)=>{
    for (const k of keys) { const x=v?.[k] ?? q.get(k) ?? q.get(k.toLowerCase()) ?? ''; if (x!==null && x!==undefined && String(x)!=='') return String(x); }
    return '';
  };
  let extra={}; try { extra=JSON.parse(first('extra')||'{}'); if (!extra || typeof extra!=='object') extra={}; } catch (_) { extra={}; }
  let tr=(first('type','net','network','transport')||'').toLowerCase();
  if (!tr) tr=['hysteria','hysteria2','hy2','tuic','juicity'].includes(scheme)?'quic':'tcp';
  if (tr==='none'||tr==='auto') tr='tcp';
  let sec=(first('security','tls','streamSecurity','stream_security')||'').toLowerCase();
  let cipher=first('method','cipher'); const ssr=scheme==='ssr'?decodeSsr(link):null;
  if (['ss','shadowsocks'].includes(scheme) && !cipher) {
    const encoded=link.slice(5).split('#')[0].split('?')[0];
    if (!encoded.includes('@')) cipher=(b64decode(encoded.split(':')[0]).split(':')[0]||'').split('@')[0];
  }
  if (ssr) cipher=ssr.method||cipher;
  const flow=first('flow'), mode=first('mode')||String(extra.mode||''), header=first('headerType','header_type'), alpn=first('alpn');
  const service=first('serviceName','service_name')||String(extra.serviceName||''), authority=first('authority'), fp=first('fp','fingerprint'), sni=first('sni','serverName','servername');
  const pbk=first('pbk','publicKey','public_key'), sid=first('sid','shortId','short_id');
  if (!sec && pbk && (sid||sni)) sec='reality';
  else if (!sec && ['trojan','trojan-go','hysteria','hysteria2','hy2','tuic','juicity','anytls','naive','naive+https'].includes(scheme)) sec='tls';
  else if (!sec && ['ss','ssr','shadowsocks'].includes(scheme)) sec='encrypted';
  else if (!sec && scheme==='ssh') sec='ssh'; else if (!sec && ['wireguard','wg'].includes(scheme)) sec='wireguard'; else if (!sec && (sni||alpn||fp)) sec='tls';
  const transport=TRANSPORT[tr]||tr.toUpperCase(), security=SECURITY[sec]||sec.toUpperCase()||'Unspecified';
  const parts=[transport,security]; if (flow) parts.push(flow); else if (mode) parts.push(mode);
  if (header && !['none','auto'].includes(header.toLowerCase())) parts.push('Header:'+header);
  if (cipher) parts.push('Cipher:'+cipher.slice(0,48));
  if (ssr) { const label=[ssr.protocol,ssr.obfs].filter(Boolean).join('/'); if (label) parts.push('SSR:'+label.slice(0,48)); }
  if (service) parts.push('Service:'+service.slice(0,48)); if (authority) parts.push('Authority:'+authority.slice(0,48)); if (alpn) parts.push('ALPN:'+alpn.replace(/,/g,'/').slice(0,36));
  return {transport,security,flow,mode,header_type:header,alpn,service_name:service,authority,fingerprint:fp,sni,cipher,scenario:parts.join(' · ')};
}
function formatStamp(format, now) {
  const d=now;
  if (format==='unix') return String(Math.floor(d.getTime()/1000));
  if (format==='unix_ms') return String(d.getTime());
  if (format==='iso_utc') return d.toISOString().replace(/\.\d{3}Z$/,'Z');
  if (format==='iso' || format==='@local_iso') return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  if (format==='jalali' || format==='jalali_datetime' || format==='jalali_compact') {
    const opt={calendar:'persian', numberingSystem:'latn', year:'numeric', month:'2-digit', day:'2-digit'};
    const parts=new Intl.DateTimeFormat('en-US-u-ca-persian-nu-latn', opt).formatToParts(d);
    const get=t=>parts.find(p=>p.type===t)?.value||'00';
    const date=`${get('year')}-${get('month')}-${get('day')}`;
    if (format==='jalali') return date;
    if (format==='jalali_compact') return `${get('year')}${get('month')}${get('day')}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`;
    return `${date}_${pad(d.getHours())}-${pad(d.getMinutes())}-${pad(d.getSeconds())}`;
  }
  const weekday=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'][d.getDay()];
  const month=['January','February','March','April','May','June','July','August','September','October','November','December'][d.getMonth()];
  const vals={ '%Y':String(d.getFullYear()),'%y':String(d.getFullYear()).slice(-2),'%m':pad(d.getMonth()+1),'%d':pad(d.getDate()),'%H':pad(d.getHours()),'%M':pad(d.getMinutes()),'%S':pad(d.getSeconds()),'%I':pad((d.getHours()%12)||12),'%p':d.getHours()<12?'AM':'PM','%A':weekday,'%a':weekday.slice(0,3),'%B':month,'%b':month.slice(0,3),'%j':String(Math.floor((d-new Date(d.getFullYear(),0,0))/86400000)).padStart(3,'0'),'%w':String(d.getDay()),'%u':String(d.getDay()||7),'%%':'%'};
  if (format==='@time12') return `${pad((d.getHours()%12)||12)}-${pad(d.getMinutes())}-${pad(d.getSeconds())}_${d.getHours()<12?'AM':'PM'}`;
  if (format==='@time24') return `${pad(d.getHours())}-${pad(d.getMinutes())}-${pad(d.getSeconds())}`;
  if (format==='@weekday') return weekday;
  return String(format||'%Y%m%d_%H%M%S').replace(/%[A-Za-z%]/g, token=>vals[token]??token).replace(/ /g,'_');
}
function pad(v) { return String(v).padStart(2,'0'); }
async function waitPause() {
  while (paused && !cancelled) await new Promise(resolve=>setTimeout(resolve,35));
}
async function resolveOne(host) {
  if (!host) return {code:'',flag:''};
  try {
    let ip=host;
    if (/^(?:10\.|127\.|169\.254\.|192\.168\.|172\.(?:1[6-9]|2[0-9]|3[01])\.)/.test(host) || host==='localhost' || host.endsWith('.local')) return {code:'',flag:''};
    if (!/^\d{1,3}(?:\.\d{1,3}){3}$/.test(host) && !host.includes(':')) {
      const dns=await fetch(`https://cloudflare-dns.com/dns-query?name=${encodeURIComponent(host)}&type=A`,{headers:{accept:'application/dns-json'},signal:AbortSignal.timeout(4500)});
      if (!dns.ok) throw new Error('DNS lookup failed');
      const data=await dns.json(); ip=(data.Answer||[]).find(x=>x.type===1)?.data||'';
      if(!ip) { const dns6=await fetch(`https://cloudflare-dns.com/dns-query?name=${encodeURIComponent(host)}&type=AAAA`,{headers:{accept:'application/dns-json'},signal:AbortSignal.timeout(4500)}); if(dns6.ok) { const d6=await dns6.json(); ip=(d6.Answer||[]).find(x=>x.type===28)?.data||''; } }
    }
    if (!ip) return {code:'',flag:''};
    const providers=[`https://ipwho.is/${encodeURIComponent(ip)}`,`https://ipapi.co/${encodeURIComponent(ip)}/json/`];
    for (const url of providers) {
      try {
        const r=await fetch(url,{headers:{accept:'application/json'},signal:AbortSignal.timeout(4500)}); if (!r.ok) continue;
        const d=await r.json(); const code=String(d.country_code||d.country_code_iso||'').toUpperCase(); const f=countryFlag(code);
        if (f) return {code,flag:f};
      } catch (_) {}
    }
  } catch (_) {}
  return {code:'',flag:''};
}
async function mapLimit(items, limit, fn, onProgress) {
  let next=0, done=0; const out=new Map();
  const workers=Array.from({length:Math.max(1,Math.min(limit,items.length||1))},async()=>{
    while (true) {
      const i=next++; if (i>=items.length) break;
      if (cancelled) break;
      const result=await fn(items[i]); out.set(items[i],result); done++; onProgress?.(done,items.length,items[i]);
    }
  });
  await Promise.all(workers); return out;
}
async function run(message) {
  paused=false; cancelled=false; pauseWaiters=[];
  try {
    try {
      const response=await fetch(new URL('./country_names.json', self.location.href)); if (response.ok) { countryNames=await response.json(); countryNameKeys=Object.keys(countryNames).sort((a,b)=>b.length-a.length); const escaped=countryNameKeys.map(x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')); countryNamePattern=new RegExp('(?<![a-z])('+escaped.join('|')+')(?![a-z])','i'); }
    } catch (_) { countryNames={}; }
    const {candidates,invalid}=extractLinks(message.input||'');
    if (!candidates.length) throw new Error('لینک کانفیگ معتبری پیدا نشد. لینک‌ها را وارد کن یا متن Base64 سابسکریپشن را قرار بده.');
    const o=message.options||{}; const now=new Date();
    const rows=[], seen=new Set(), stats={total:candidates.length,renamed:0,failed:0,duplicates:0,unknown:0,invalid,protocols:{},countries:{},scenarios:{},geo_enabled:!!o.flag_enabled,geo_resolved:0,geo_unknown:0,geo_skipped:0,country_preserved:0};
    const filter=String(o.filter_protocol||'').trim().toLowerCase();
    const active=[];
    for (let i=0;i<candidates.length;i++) {
      const link=candidates[i]; const scheme=link.split(':',1)[0].toLowerCase(); const p=protocol(link);
      if (filter && ![p.toLowerCase(),scheme].includes(filter)) continue;
      const identity=link.split('#',1)[0].trim(); const duplicate=seen.has(identity); seen.add(identity);
      const meta=parseMeta(link);
      const row={index:i+1,original:link,protocol:p,host:hostOf(link),old_name:oldName(link),transport:meta.transport,security:meta.security,flow:meta.flow,scenario:meta.scenario,status:'ready',country_code:'',flag:'',new_name:'',renamed:'',error:''};
      if (o.remove_duplicates!==false && duplicate) { row.status='duplicate'; stats.duplicates++; }
      else { active.push(row); stats.protocols[p]=(stats.protocols[p]||0)+1; stats.scenarios[meta.scenario]=(stats.scenarios[meta.scenario]||0)+1; }
      rows.push(row);
      if (i%1500===1499) { post('progress',{phase:'analyze',progress:Math.min(18,Math.round((i+1)/candidates.length*18)),processed:0,total:candidates.length,message:`تحلیل ${(i+1).toLocaleString('fa-IR')} از ${candidates.length.toLocaleString('fa-IR')} کانفیگ`}); await new Promise(r=>setTimeout(r,0)); }
    }
    if (!active.length) { post('done',{rows,output:'',stats,message:stats.duplicates?'تمام ورودی‌های منطبق تکراری بودند.':'هیچ کانفیگی با فیلتر انتخاب‌شده مطابقت نداشت.',elapsed:Date.now()-message.startedAt}); return; }
    let geo=new Map();
    if (o.flag_enabled) {
      const unique=[...new Set(active.filter(x=>!(o.preserve_country!==false && explicitFlag(x.old_name))).map(x=>x.host).filter(Boolean))];
      stats.geo_skipped=Math.max(0,active.length-unique.length);
      const cache=message.geoCache||{}; const stale=[];
      for(const h of unique) { if(cache[h] && cache[h].expires>Date.now()) geo.set(h,{code:cache[h].code||'',flag:cache[h].flag||''}); else stale.push(h); }
      post('progress',{phase:'geolocation',progress:20,processed:0,total:stale.length,message:`تشخیص کشور ${stale.length.toLocaleString('fa-IR')} میزبان یکتا`});
      const fresh=await mapLimit(stale, Math.max(1,Math.min(12,Number(o.max_threads)||8)), resolveOne,(done,total,host)=>{ post('progress',{phase:'geolocation',progress:20+Math.round(15*done/Math.max(1,total)),processed:done,total,message:`GeoIP ${done.toLocaleString('fa-IR')} / ${total.toLocaleString('fa-IR')}: ${host.slice(0,45)}`}); });
      for(const [h,r] of fresh) { geo.set(h,r); cache[h]={...r,expires:Date.now()+(r.flag?30:0.03)*86400000}; }
      post('cache',{geoCache:cache});
    }
    const batchStamp=o.timestamp_enabled?formatStamp(o.timestamp_format,now):'';
    const outputLines=[]; const toProcess=active.length; const updateEvery=Math.max(1,Math.floor(toProcess/120)); let processed=0;
    for (let i=0;i<active.length;i++) {
      await waitPause(); const row=active[i]; if(cancelled){row.status='cancelled';row.renamed=row.original;continue;}
      let country=''; const oldCountry=o.preserve_country!==false?explicitFlag(row.old_name):'';
      if(oldCountry) { country=oldCountry; stats.country_preserved++; }
      else if(o.flag_enabled) {
        const g=geo.get(row.host)||{code:'',flag:''}; row.country_code=g.code||''; country=g.flag||'';
        if(country) stats.geo_resolved++; else stats.geo_unknown++;
      } else if(row.host) stats.geo_skipped++;
      if(!country && o.unknown_flag_enabled && o.flag_enabled) { country=UNKNOWN_FLAG; stats.unknown++; }
      else if(!country && o.unknown_flag_enabled && !o.flag_enabled) { /* GeoIP is opt-in; no fake unknown flags. */ }
      row.flag=country;
      const stamp=batchStamp;
      const number=Math.max(0,Number(o.start_num)||0)+i;
      let name=`${String(o.prefix??'Node-')}${number}`; if(stamp) name+=`_${stamp}`;
      if(country) name=o.country_position==='suffix'?`${name} ${country}`:`${country} ${name}`;
      try { row.renamed=rename(row.original,name); row.new_name=name; row.status='success'; stats.renamed++; if(country) stats.countries[country]=(stats.countries[country]||0)+1; }
      catch(err) { row.error=String(err?.message||err).slice(0,240);row.renamed=row.original;row.status='failed';stats.failed++; }
      processed++;
      if(processed%updateEvery===0||processed===toProcess) {
        const progress=35+Math.round(processed/toProcess*65);
        post('progress',{phase:'renaming',progress,processed,total:toProcess,message:`نام‌گذاری ${processed.toLocaleString('fa-IR')} / ${toProcess.toLocaleString('fa-IR')}`,stats:{...stats}});
        await new Promise(r=>setTimeout(r,0));
      }
    }
    const sort=o.sort_by||'none';
    if(sort==='name') rows.sort((a,b)=>(a.new_name||a.old_name||'').localeCompare(b.new_name||b.old_name||''));
    else if(sort==='country') rows.sort((a,b)=>(a.country_code||'ZZ').localeCompare(b.country_code||'ZZ')||a.index-b.index);
    else if(sort==='protocol') rows.sort((a,b)=>a.protocol.localeCompare(b.protocol));
    for(const row of rows) if(row.status!=='duplicate' && row.renamed) outputLines.push(row.renamed);
    stats.geo_unknown=stats.geo_unknown||0; stats.unknown=stats.geo_unknown;
    post('done',{rows,output:outputLines.join('\n'),stats,message:cancelled?'پردازش به درخواست کاربر متوقف شد.':'پردازش با موفقیت پایان یافت.',cancelled,elapsed:Date.now()-message.startedAt});
  } catch(err) { post('failed',{message:String(err?.message||err)}); }
}
self.onmessage=(event)=>{
  const m=event.data||{};
  if(m.type==='start') run(m);
  else if(m.type==='pause') paused=true;
  else if(m.type==='resume') paused=false;
  else if(m.type==='cancel') { cancelled=true; paused=false; }
};

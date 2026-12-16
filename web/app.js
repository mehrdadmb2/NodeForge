(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const TOKEN = window.APP_SESSION_TOKEN || '';
  const STATIC_MODE = window.NODEFORGE_STATIC_MODE === true || !TOKEN || TOKEN === '__APP_TOKEN__';
  const PAGE_NAMES = { overview: 'نمای کلی و آمار', workbench: 'میزکار اصلی', github: 'انتشار در GitHub', settings: 'تنظیمات', activity: 'گزارش فعالیت' };
  const DEFAULTS = {
    prefix: 'Node-', start_num: 0, timestamp_enabled: false, timestamp_format: '%Y%m%d_%H%M%S',
    flag_enabled: false, unknown_flag_enabled: false, preserve_country: true, country_position: 'prefix',
    theme: 'midnight', language: 'fa', max_threads: 8, remove_duplicates: true, sort_by: 'none',
    filter_protocol: '', github_token: '', github_repo: 'mehrdadmb2/V2ray_Sub', github_path: 'Mix.txt',
    github_branch: 'main', upload_mode: 'replace', remember_token: false, geo_cache_days: 30
  };
  let currentSettings = { ...DEFAULTS };
  let latestJob = null;
  let latestLogs = { activity: [], disk: [] };
  let pollHandle = null;
  let pollBusy = false;
  let activeInput = 'mainInput';
  let lastRenderedOutput = null;
  let lastOutputRevision = -1;
  let resultPage = 1;
  let resultPages = 1;
  let resultSearchTimer = null;
  let detailOriginal = '';
  let detailRenamed = '';
  let toastId = 0;

  async function api(path, payload) {
    if (STATIC_MODE) {
      if (!window.NodeForgeStatic) throw new Error('موتور مستقل GitHub Pages بارگذاری نشده است. فایل‌های static-engine.js و nodeforge-worker.js را بررسی کن.');
      const result = await window.NodeForgeStatic.api(path, payload);
      if (result?.ok === false) throw new Error(result.error || result.message || 'درخواست ناموفق بود.');
      return result;
    }
    const opts = { method: payload === undefined ? 'GET' : 'POST', cache: 'no-store', headers: { 'Accept': 'application/json', 'X-App-Token': TOKEN } };
    if (payload !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.headers['X-App-Token'] = TOKEN;
      opts.body = JSON.stringify(payload);
    }
    const response = await fetch(path, opts);
    let data;
    try { data = await response.json(); } catch (_) { data = { ok: false, error: `HTTP ${response.status}` }; }
    if (!response.ok || data.ok === false) throw new Error(data.error || data.message || `درخواست ناموفق بود (HTTP ${response.status})`);
    return data;
  }

  function toast(message, type = 'success', duration = 4300) {
    const stack = $('toastStack');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    const icon = type === 'error' ? '!' : type === 'warning' ? '⚠' : '✓';
    const p = document.createElement('p'); p.textContent = message;
    const close = document.createElement('button'); close.type = 'button'; close.textContent = '×'; close.setAttribute('aria-label', 'بستن');
    close.addEventListener('click', () => el.remove());
    const ico = document.createElement('span'); ico.className = 'toast-icon'; ico.textContent = icon;
    el.append(ico, p, close); stack.appendChild(el);
    const id = ++toastId;
    window.setTimeout(() => { if (el.isConnected) { el.style.opacity = '0'; el.style.transform = 'translateX(-10px)'; window.setTimeout(() => el.remove(), 250); } }, duration + id * 0);
  }

  function faNumber(value) {
    const n = Number(value ?? 0);
    return Number.isFinite(n) ? n.toLocaleString('fa-IR') : '۰';
  }

  function setBusy(isBusy) {
    ['runButton', 'quickRun'].forEach(id => { if ($(id)) $(id).disabled = isBusy; });
    $('pauseButton').disabled = !isBusy;
    $('cancelButton').disabled = !isBusy;
    $('workbenchStatus').textContent = isBusy ? 'پردازش در حال اجراست' : 'موتور آماده است';
    ['outputStatus', 'quickOutputStatus'].forEach(id => {
      const el = $(id); if (!el) return;
      el.classList.toggle('busy', isBusy);
      el.innerHTML = `<i></i>${isBusy ? 'در حال پردازش' : 'آماده'}`;
    });
  }

  function goToPage(name) {
    if (!PAGE_NAMES[name]) return;
    document.querySelectorAll('.page').forEach(page => page.classList.toggle('active', page.id === `page-${name}`));
    document.querySelectorAll('.nav-item').forEach(item => item.classList.toggle('active', item.dataset.page === name));
    $('pageTitle').textContent = PAGE_NAMES[name];
    document.title = `${PAGE_NAMES[name]} · NodeForge`;
    $('sidebar').classList.remove('open'); $('mobileScrim').classList.remove('visible');
    if (name === 'activity') refreshLogs();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function fieldBool(id, fallback = false) { return $(id) ? $(id).checked : fallback; }
  function fieldValue(id, fallback = '') { return $(id) ? $(id).value : fallback; }
  function timestampFormatValue() {
    const selected = fieldValue('optTimestampFormat', currentSettings.timestamp_format || '%Y%m%d_%H%M%S');
    return selected === 'custom' ? (fieldValue('optTimestampCustom', currentSettings.timestamp_custom || '%Y%m%d_%H%M%S').trim() || '%Y%m%d_%H%M%S') : selected;
  }
  function updateTimestampFormatUI() {
    const custom = $('optTimestampFormat')?.value === 'custom';
    const field = $('optTimestampCustomWrap');
    if (field) field.classList.toggle('visible', custom);
  }
  function getOptions(fromQuick = false) {
    const opts = { ...currentSettings };
    opts.prefix = fromQuick ? fieldValue('quickPrefix', currentSettings.prefix) : fieldValue('optPrefix', fieldValue('setPrefix', currentSettings.prefix));
    opts.start_num = Math.max(0, parseInt(fromQuick ? currentSettings.start_num : fieldValue('optStart', currentSettings.start_num), 10) || 0);
    opts.timestamp_enabled = fromQuick ? Boolean(currentSettings.timestamp_enabled) : fieldBool('optTimestamp', currentSettings.timestamp_enabled);
    opts.timestamp_format = timestampFormatValue();
    opts.flag_enabled = fromQuick ? fieldBool('quickFlags', currentSettings.flag_enabled) : fieldBool('optFlags', currentSettings.flag_enabled);
    opts.unknown_flag_enabled = fromQuick ? fieldBool('setPirate', currentSettings.unknown_flag_enabled) : fieldBool('optPirate', currentSettings.unknown_flag_enabled);
    opts.preserve_country = fromQuick ? Boolean(currentSettings.preserve_country) : fieldBool('optPreserve', currentSettings.preserve_country);
    opts.remove_duplicates = fromQuick ? Boolean(currentSettings.remove_duplicates) : fieldBool('optDuplicates', currentSettings.remove_duplicates);
    opts.country_position = document.querySelector('input[name="countryPosition"]:checked')?.value || currentSettings.country_position || 'prefix';
    opts.max_threads = fromQuick ? Number(currentSettings.max_threads || 5) : Math.max(1, Math.min(12, parseInt(fieldValue('optThreads', currentSettings.max_threads), 10) || 5));
    opts.filter_protocol = fromQuick ? '' : fieldValue('optProtocol', currentSettings.filter_protocol).trim();
    opts.sort_by = fieldValue(fromQuick ? 'setSort' : 'optSort', currentSettings.sort_by) || 'none';
    // Do not send GitHub credentials with a configuration-processing request.
    delete opts.github_token; delete opts.remember_token;
    return opts;
  }

  function populateSettingsForm(settings) {
    currentSettings = { ...DEFAULTS, ...(settings || {}) };
    const setVal = (id, value) => { if ($(id) && value !== undefined && value !== null) $(id).value = value; };
    const setCheck = (id, value) => { if ($(id)) $(id).checked = Boolean(value); };
    setVal('quickPrefix', currentSettings.prefix); setCheck('quickFlags', currentSettings.flag_enabled);
    setVal('optPrefix', currentSettings.prefix); setVal('optStart', currentSettings.start_num);
    setCheck('optTimestamp', currentSettings.timestamp_enabled);
    const timestampChoices = Array.from($('optTimestampFormat')?.options || []).map(option => option.value);
    const formatKnown = timestampChoices.includes(currentSettings.timestamp_format);
    setVal('optTimestampFormat', formatKnown ? currentSettings.timestamp_format : 'custom');
    setVal('optTimestampCustom', formatKnown ? (currentSettings.timestamp_custom || '%Y%m%d_%H%M%S') : currentSettings.timestamp_format);
    updateTimestampFormatUI();
    setCheck('optFlags', currentSettings.flag_enabled); setCheck('optPirate', currentSettings.unknown_flag_enabled);
    setCheck('optPreserve', currentSettings.preserve_country); setCheck('optDuplicates', currentSettings.remove_duplicates);
    setVal('optProtocol', currentSettings.filter_protocol); setVal('optSort', currentSettings.sort_by); setVal('optThreads', currentSettings.max_threads);
    const position = document.querySelector(`input[name="countryPosition"][value="${currentSettings.country_position}"]`);
    if (position) position.checked = true;
    setVal('setPrefix', currentSettings.prefix); setVal('setStart', currentSettings.start_num);
    setVal('setThreads', currentSettings.max_threads); setVal('setSort', currentSettings.sort_by);
    setCheck('setPirate', currentSettings.unknown_flag_enabled); setCheck('setPreserve', currentSettings.preserve_country); setCheck('setDuplicates', currentSettings.remove_duplicates);
    populateGitHubFields();
  }

  function collectSettingsForm(includeToken = true) {
    const out = { ...currentSettings };
    out.prefix = fieldValue('setPrefix', fieldValue('optPrefix', currentSettings.prefix));
    out.start_num = Math.max(0, parseInt(fieldValue('setStart', currentSettings.start_num), 10) || 0);
    out.timestamp_enabled = fieldBool('optTimestamp', currentSettings.timestamp_enabled);
    out.timestamp_format = timestampFormatValue();
    if ($('optTimestampFormat')?.value === 'custom') out.timestamp_custom = out.timestamp_format;
    out.flag_enabled = fieldBool('optFlags', currentSettings.flag_enabled);
    out.country_position = document.querySelector('input[name="countryPosition"]:checked')?.value || currentSettings.country_position;
    out.filter_protocol = fieldValue('optProtocol', currentSettings.filter_protocol);
    out.unknown_flag_enabled = fieldBool('optPirate', currentSettings.unknown_flag_enabled);
    out.preserve_country = fieldBool('optPreserve', currentSettings.preserve_country);
    out.remove_duplicates = fieldBool('optDuplicates', currentSettings.remove_duplicates);
    out.max_threads = Math.max(1, Math.min(12, parseInt(fieldValue('optThreads', currentSettings.max_threads), 10) || 5));
    out.max_threads = Math.max(1, Math.min(12, parseInt(fieldValue('setThreads', currentSettings.max_threads), 10) || 5));
    out.sort_by = fieldValue('optSort', fieldValue('setSort', currentSettings.sort_by)) || 'none';
    out.unknown_flag_enabled = fieldBool('setPirate', currentSettings.unknown_flag_enabled);
    out.preserve_country = fieldBool('setPreserve', currentSettings.preserve_country);
    out.remove_duplicates = fieldBool('setDuplicates', currentSettings.remove_duplicates);
    out.github_repo = fieldValue('ghRepo', currentSettings.github_repo).trim();
    out.github_path = fieldValue('ghPath', currentSettings.github_path).trim();
    out.github_branch = fieldValue('ghBranch', currentSettings.github_branch).trim();
    out.upload_mode = fieldValue('ghMode', currentSettings.upload_mode);
    out.remember_token = fieldBool('ghRemember', currentSettings.remember_token);
    if (includeToken) out.github_token = (fieldValue('quickGhToken', '').trim() || fieldValue('ghToken', '').trim() || String(currentSettings.github_token || '').trim());
    else if (!out.remember_token) out.github_token = '';
    return out;
  }

  function populateGitHubFields() {
    if (!$('ghRepo')) return;
    const token = currentSettings.remember_token && currentSettings.github_token ? currentSettings.github_token : ($('ghToken').value || '');
    const values = {
      ghRepo: currentSettings.github_repo || DEFAULTS.github_repo,
      ghBranch: currentSettings.github_branch || 'main', ghPath: currentSettings.github_path || 'Mix.txt',
      ghMode: currentSettings.upload_mode || 'replace', ghRemember: Boolean(currentSettings.remember_token),
      ghToken: token,
      quickGhRepo: currentSettings.github_repo || DEFAULTS.github_repo,
      quickGhBranch: currentSettings.github_branch || 'main', quickGhPath: currentSettings.github_path || 'Mix.txt',
      quickGhMode: currentSettings.upload_mode || 'replace', quickGhRemember: Boolean(currentSettings.remember_token),
      quickGhToken: token
    };
    Object.entries(values).forEach(([id, value]) => { if ($(id)) { if ($(id).type === 'checkbox') $(id).checked = Boolean(value); else $(id).value = value; } });
  }

  async function saveSettings({ showToast = true, includeToken = true } = {}) {
    const settings = collectSettingsForm(includeToken);
    try {
      const data = await api('/api/save-settings', { settings });
      const previousToken = fieldValue('ghToken');
      currentSettings = { ...currentSettings, ...data.settings };
      // Keep an unsaved token in memory for this session; the backend will only persist it when opted in.
      if (!settings.remember_token) {
        currentSettings.github_token = '';
        $('ghToken').value = previousToken;
      }
      if (showToast) toast('تنظیمات با موفقیت ذخیره شد.');
      return true;
    } catch (error) { toast(error.message, 'error'); return false; }
  }

  async function startProcessing(inputId, quick = false) {
    const input = $(inputId);
    const content = input.value.trim();
    if (!content) { toast('ابتدا لینک کانفیگ یا متن سابسکریپشن را وارد کن.', 'warning'); input.focus(); return; }
    activeInput = inputId;
    try {
      const response = await api('/api/process', { input: content, options: getOptions(quick) });
      $('mainOutput').value = ''; $('quickOutput').value = ''; renderResults([], 0); $('tableFootnote').textContent = 'پردازش جدید شروع شد؛ نتایج پس از تکمیل قابل مرور هستند.';
      $('quickSummary').innerHTML = '<div class="summary-orbit">NF</div><strong>در حال پردازش…</strong><span>تحلیل پروتکل‌ها و تشخیص کشورها</span>';
      lastRenderedOutput = null;
      setBusy(true); toast(response.message, 'success');
      goToPage(quick ? 'overview' : 'workbench');
      if (quick) $('quickSummary').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      await refreshState();
    } catch (error) { toast(error.message, 'error'); }
  }

  async function controlJob(action) {
    try { const result = await api('/api/control', { action }); toast(result.message, 'success'); await refreshState(); }
    catch (error) { toast(error.message, 'error'); }
  }

  function syncInput(sourceId, targetId) {
    const source = $(sourceId), target = $(targetId);
    if (!source || !target) return;
    const sourceValue = source.value;
    if (target.value !== sourceValue) target.value = sourceValue;
    updateInputCount();
  }
  function updateInputCount() {
    const text = $('mainInput').value;
    const n = text.split(/\r?\n/).filter(line => line.trim() && !line.trim().startsWith('#') && !line.trim().startsWith(';')).length;
    $('inputCount').textContent = `${faNumber(n)} خط`;
  }

  async function pasteTo(targetId) {
    try {
      let value = '';
      if (navigator.clipboard && navigator.clipboard.readText) value = await navigator.clipboard.readText();
      else throw new Error('Clipboard API unavailable');
      $(targetId).value = value; activeInput = targetId;
      const other = targetId === 'mainInput' ? 'quickInput' : 'mainInput';
      $(other).value = value; updateInputCount(); toast('متن از کلیپ‌بورد چسبانده شد.');
    } catch (_) {
      const manually = window.prompt('دسترسی به کلیپ‌بورد ممکن نیست. متن را دستی اینجا وارد کن و سپس آن را در ورودی بچسبان.');
      if (manually !== null) { $(targetId).value = manually; $(targetId === 'mainInput' ? 'quickInput' : 'mainInput').value = manually; updateInputCount(); }
    }
  }

  function selectFile(targetId) { activeInput = targetId; $('filePicker').value = ''; $('filePicker').click(); }
  $('filePicker').addEventListener('change', async (event) => {
    const file = event.target.files?.[0]; if (!file) return;
    if (file.size > 16 * 1024 * 1024) { toast('حجم فایل بیشتر از ۱۶ مگابایت است.', 'warning'); return; }
    try {
      const text = await file.text();
      $(activeInput).value = text;
      $('mainInput').value = text; $('quickInput').value = text; updateInputCount();
      toast(`فایل «${file.name}» بارگذاری شد.`);
    } catch (error) { toast(`خواندن فایل ناموفق بود: ${error.message}`, 'error'); }
  });

  function openFetchDialog(targetId) { activeInput = targetId; $('subscriptionUrl').value = ''; $('urlDialog').showModal(); $('subscriptionUrl').focus(); }
  async function fetchSubscription() {
    const url = $('subscriptionUrl').value.trim();
    if (!url) { toast('آدرس سابسکریپشن را وارد کن.', 'warning'); return; }
    const btn = $('fetchSubscriptionConfirm'); btn.disabled = true; btn.textContent = 'در حال دریافت…';
    try {
      const data = await api('/api/fetch', { url });
      $(activeInput).value = data.text; $('mainInput').value = data.text; $('quickInput').value = data.text; updateInputCount();
      $('urlDialog').close(); toast(`سابسکریپشن دریافت شد (${faNumber(data.lines)} خط).`);
    } catch (error) { toast(error.message, 'error'); }
    finally { btn.disabled = false; btn.textContent = 'دریافت محتوا ↗'; }
  }

  async function copyText(text, successMessage) {
    if (!text.trim()) { toast('خروجی خالی است.', 'warning'); return; }
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard API unavailable');
      await navigator.clipboard.writeText(text); toast(successMessage || 'متن کپی شد.');
    } catch (_) {
      const ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); toast(successMessage || 'متن کپی شد.'); } catch (_) { toast('کپی خودکار ممکن نیست؛ متن را دستی انتخاب کن.', 'warning'); }
      ta.remove();
    }
  }

  function downloadBlob(filename, content, mime = 'text/plain;charset=utf-8') {
    const blob = new Blob(['\ufeff', content], { type: mime });
    const url = URL.createObjectURL(blob); const anchor = document.createElement('a');
    anchor.href = url; anchor.download = filename; document.body.appendChild(anchor); anchor.click(); anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1500);
  }
  function exportOutput(format) {
    const output = $('mainOutput').value || $('quickOutput').value;
    if (!output.trim()) { toast('خروجی برای ذخیره وجود ندارد.', 'warning'); return; }
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
    if (format === 'txt') downloadBlob(`renamed-configs-${timestamp}.txt`, output + '\n');
    else if (format === 'json') {
      const links = output.split(/\r?\n/).filter(Boolean).map((link, index) => ({ index: index + 1, protocol: protocolOf(link), link }));
      downloadBlob(`renamed-configs-${timestamp}.json`, JSON.stringify(links, null, 2), 'application/json;charset=utf-8');
    } else {
      const data = [['index', 'protocol', 'link'], ...output.split(/\r?\n/).filter(Boolean).map((link, i) => [i + 1, protocolOf(link), link])];
      const csv = data.map(row => row.map(value => `"${String(value).replace(/"/g, '""')}"`).join(',')).join('\r\n');
      downloadBlob(`renamed-configs-${timestamp}.csv`, csv, 'text/csv;charset=utf-8');
    }
    toast(`فایل ${format.toUpperCase()} آماده شد.`);
  }
  function protocolOf(link) { const scheme = (link.split(':', 1)[0] || '').toLowerCase(); return ({ss:'Shadowsocks',vmess:'VMess',vless:'VLESS',hysteria2:'Hysteria2',hy2:'Hysteria2',hysteria:'Hysteria',trojan:'Trojan',tuic:'TUIC',wireguard:'WireGuard',shadowtls:'ShadowTLS',anytls:'AnyTLS',snell:'Snell',mieru:'Mieru',brook:'Brook',naive:'NaiveProxy',juicity:'Juicity'})[scheme] || scheme.toUpperCase() || 'Other'; }

  function renderStats(job) {
    const stats = job.stats || {};
    const total = Number(stats.total || 0), renamed = Number(stats.renamed || 0), unknown = Number(stats.geo_unknown ?? stats.unknown ?? 0), duplicates = Number(stats.duplicates || 0);
    $('statTotal').textContent = faNumber(total); $('statRenamed').textContent = faNumber(renamed);
    $('statUnknown').textContent = faNumber(unknown); $('statDuplicates').textContent = faNumber(duplicates);
    $('heroProcessed').textContent = faNumber(renamed); $('heroUnknown').textContent = faNumber(unknown);
    $('renamedBar').style.width = `${total ? Math.min(100, renamed / total * 100) : 0}%`;
    $('unknownBar').style.width = `${total ? Math.min(100, unknown / total * 100) : 0}%`;
    $('duplicateBar').style.width = `${total ? Math.min(100, duplicates / total * 100) : 0}%`;
    $('wbRenamed').textContent = faNumber(renamed); $('wbFailed').textContent = faNumber(stats.failed || 0);
    $('wbDuplicate').textContent = faNumber(duplicates); $('wbUnknown').textContent = faNumber(unknown);
    const protocols = stats.protocols || {}; renderProtocolChart(protocols);
  }
  function renderProtocolChart(protocols) {
    const root = $('protocolChart'); const items = Object.entries(protocols).sort((a, b) => b[1] - a[1]);
    if (!items.length) { root.className = 'protocol-chart empty-chart'; root.innerHTML = '<div class="empty-symbol">⌁</div><span>بعد از اولین پردازش، آمار پروتکل‌ها اینجا می‌آید.</span>'; return; }
    root.className = 'protocol-chart'; const max = Math.max(...items.map(item => item[1]), 1);
    root.replaceChildren();
    items.slice(0, 8).forEach(([label, count]) => {
      const row = document.createElement('div'); row.className = 'protocol-row';
      const l = document.createElement('span'); l.className = 'proto-label'; l.textContent = label;
      const track = document.createElement('span'); track.className = 'protocol-track'; const bar = document.createElement('i'); bar.style.width = `${count / max * 100}%`; track.append(bar);
      const n = document.createElement('span'); n.className = 'protocol-count'; n.textContent = count.toLocaleString('en-US');
      row.append(l, track, n); root.append(row);
    });
  }

  function renderResults(results, total = 0) {
    const body = $('resultsBody');
    $('resultCount').textContent = `${faNumber(total)} مورد`;
    if (!results?.length) { body.innerHTML = `<tr><td colspan="8" class="empty-table">${total ? 'در این صفحه نتیجه‌ای نیست؛ صفحه‌ی دیگری را انتخاب کن.' : 'هنوز نتیجه‌ای برای نمایش نیست. پردازش را اجرا کن.'}</td></tr>`; return; }
    const fragment = document.createDocumentFragment();
    results.forEach(row => {
      const tr = document.createElement('tr');
      const values = [faNumber(row.index), row.old_name || '—', row.new_name || '—', row.host || '—'];
      const protocolCell = document.createElement('td'); protocolCell.className = 'protocol-cell';
      const protocolName = document.createElement('strong'); protocolName.textContent = row.protocol || '—';
      const scenario = document.createElement('small'); scenario.className = 'scenario-meta'; scenario.textContent = row.scenario || 'سناریو نامشخص';
      protocolCell.append(protocolName, scenario); protocolCell.title = row.scenario || row.protocol || ''; tr.append(protocolCell);
      values.forEach((value, idx) => { const td = document.createElement('td'); td.textContent = value; if (idx === 1 || idx === 2 || idx === 3) td.title = value; tr.append(td); });
      const country = document.createElement('td'); country.textContent = row.flag ? `${row.flag}${row.country_code ? ` ${row.country_code}` : ''}` : '—'; tr.append(country);
      const statusTd = document.createElement('td'); const badge = document.createElement('span'); badge.className = `status-badge status-${row.status || 'pending'}`;
      const label = ({success:'موفق',failed:'ناموفق',duplicate:'تکراری',cancelled:'لغو‌شده',ready:'در انتظار',pending:'در انتظار'})[row.status] || row.status || '—'; badge.textContent = label; if (row.error) badge.title = row.error; statusTd.append(badge); tr.append(statusTd);
      const detailTd = document.createElement('td'); const detailButton = document.createElement('button'); detailButton.type = 'button'; detailButton.className = 'button button-quiet button-small'; detailButton.textContent = 'بازکردن'; detailButton.addEventListener('click', () => showResultDetails(row)); detailTd.append(detailButton); tr.append(detailTd);
      fragment.append(tr);
    });
    body.replaceChildren(fragment);
  }

  async function refreshResults({ resetPage = false } = {}) {
    if (resetPage) resultPage = 1;
    const q = $('resultSearch').value.trim(); const status = $('statusFilter').value;
    const params = new URLSearchParams({ page: String(resultPage), page_size: '100', q, status });
    try {
      const data = await api(`/api/results?${params.toString()}`);
      resultPages = Number(data.pages || 1); resultPage = Number(data.page || resultPage);
      renderResults(data.results || [], Number(data.total || 0));
      $('resultsPageLabel').textContent = `صفحه ${faNumber(resultPage)} از ${faNumber(resultPages)}`;
      $('resultsPrev').disabled = resultPage <= 1;
      $('resultsNext').disabled = resultPage >= resultPages;
      $('tableFootnote').textContent = `جست‌وجو بین ${faNumber(data.total || 0)} نتیجه؛ هر صفحه ۱۰۰ ردیف.`;
    } catch (error) { console.error(error); }
  }

  function showResultDetails(row) {
    detailOriginal = row.original || ''; detailRenamed = row.renamed || '';
    $('resultDialogTitle').textContent = `${row.protocol || 'Config'} · #${row.index ?? ''}`;
    $('resultDetails').textContent = JSON.stringify({
      index: row.index, protocol: row.protocol, status: row.status, host: row.host,
      country_code: row.country_code, flag: row.flag, transport: row.transport, security: row.security, flow: row.flow, scenario: row.scenario, old_name: row.old_name,
      new_name: row.new_name, error: row.error || '', original: detailOriginal, renamed: detailRenamed
    }, null, 2);
    $('resultDialog').showModal();
  }

  function applyJob(job) {
    latestJob = job; setBusy(Boolean(job.running)); renderStats(job);
    const pct = Math.max(0, Math.min(100, Number(job.progress || 0)));
    $('progressBar').style.width = `${pct}%`; $('progressPercent').textContent = `${faNumber(Math.round(pct))}٪`;
    $('pauseButton').textContent = job.paused ? '▶ ادامه' : 'Ⅱ مکث';
    $('progressMessage').textContent = job.message || 'آماده'; $('progressPhase').textContent = (job.phase === 'geolocation' ? 'تشخیص موقعیت' : job.phase === 'renaming' ? 'نام‌گذاری' : job.phase === 'analyze' ? 'تحلیل ورودی' : job.phase === 'finished' ? (job.cancelled ? 'متوقف شده' : 'پایان یافته') : 'آماده');
    $('progressSpeed').textContent = job.running ? `${Number(job.rate || 0).toFixed(1)} cfg/s` : (job.elapsed ? `${Number(job.elapsed).toFixed(1)} s` : '—');
    if ($('quickPrefix').value !== currentSettings.prefix && !job.running) { /* preserve quick changes */ }
    if (job.running) {
      $('quickOutputStatus').classList.add('busy'); $('quickOutputStatus').innerHTML = '<i></i> در حال پردازش';
      $('quickSummary').innerHTML = `<div class="summary-orbit">${faNumber(pct)}٪</div><strong>پردازش در جریان است</strong><span>${escapeHtml(job.message || 'در حال اجرا…')}</span>`;
    } else if (job.finished_at) {
      $('quickOutputStatus').classList.remove('busy'); $('quickOutputStatus').innerHTML = '<i></i> تکمیل شد';
      $('outputStatus').classList.remove('busy'); $('outputStatus').innerHTML = '<i></i> تکمیل شد';
      const stats = job.stats || {};
      $('quickSummary').innerHTML = `<div class="summary-orbit">✓</div><strong>${job.cancelled ? 'پردازش متوقف شد' : 'پردازش پایان یافت'}</strong><span>${faNumber(stats.renamed || 0)} موفق · ${faNumber(stats.failed || 0)} ناموفق · ${faNumber(stats.duplicates || 0)} تکراری</span>`;
    } else {
      $('quickOutputStatus').classList.remove('busy'); $('quickOutputStatus').innerHTML = '<i></i> آماده';
    }
    $('workbenchStatus').textContent = job.running ? 'پردازش در حال اجراست' : job.finished_at ? 'آخرین پردازش تمام شده' : 'موتور آماده است';
  }
  function escapeHtml(text) { return String(text).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch])); }

  async function refreshState() {
    if (pollBusy) return; pollBusy = true;
    try {
      const data = await api('/api/state');
      const job = data.job || {};
      applyJob(job);
      const revision = Number(job.output_revision || 0);
      if (!job.running && revision !== lastOutputRevision) {
        const outputData = await api('/api/output');
        $('mainOutput').value = outputData.output || ''; $('quickOutput').value = outputData.output || '';
        lastRenderedOutput = outputData.output || ''; lastOutputRevision = Number(outputData.revision || revision);
        resultPage = 1;
        await refreshResults();
      }
      if (data.settings) {
        // Refresh settings only during initial load, to avoid overwriting edits while the user is typing.
        if (!window.__initialSettingsLoaded) { populateSettingsForm(data.settings); window.__initialSettingsLoaded = true; }
        currentSettings = { ...currentSettings, ...data.settings };
        $('connectionLabel').textContent = STATIC_MODE ? 'موتور مستقل مرورگر فعال است · GitHub Pages' : 'اتصال محلی برقرار است';
      }
    } catch (error) { $('connectionLabel').textContent = 'اتصال دوباره لازم است'; console.error(error); }
    finally { pollBusy = false; }
  }

  async function refreshLogs() {
    try {
      const data = await api('/api/logs'); latestLogs = data.logs || { activity: [], disk: [] };
      renderLogs(latestLogs);
    } catch (error) { toast(`دریافت گزارش‌ها ناموفق بود: ${error.message}`, 'error'); }
  }
  function renderLogs(logs) {
    const root = $('activityList'); root.replaceChildren();
    if (!logs.activity?.length) { root.innerHTML = '<div class="empty-state">رویداد جدیدی در این نشست ثبت نشده است.</div>'; }
    else logs.activity.forEach(item => {
      const entry = document.createElement('div'); entry.className = 'activity-item';
      const icon = document.createElement('span'); icon.className = `activity-icon ${item.level === 'error' ? 'error' : item.level === 'warning' ? 'warning' : ''}`; icon.textContent = item.level === 'error' ? '!' : item.level === 'warning' ? '⚠' : '✓';
      const content = document.createElement('div'); content.className = 'activity-content';
      const level = document.createElement('div'); level.className = `activity-level ${item.level || 'info'}`; level.textContent = (item.level || 'info').toUpperCase();
      const p = document.createElement('p'); p.textContent = item.message || '';
      const time = document.createElement('time'); time.textContent = item.time || '';
      content.append(level, p, time); entry.append(icon, content); root.append(entry);
    });
    $('diskLogs').textContent = logs.disk?.length ? logs.disk.join('\n') : 'هنوز گزارشی برای امروز ثبت نشده است.';
  }

  function githubPayload() { return collectSettingsForm(true); }
  async function testGitHub() {
    const btn = $('testGitHub'); btn.disabled = true; const original = btn.textContent; btn.textContent = 'در حال بررسی…';
    try { const res = await api('/api/test-github', { settings: githubPayload() }); toast(res.message); $('githubNotice').innerHTML = `<span>✓</span><div><b>اتصال موفق</b><p>${escapeHtml(res.message)}</p></div>`; }
    catch (error) { toast(error.message, 'error'); $('githubNotice').innerHTML = `<span>!</span><div><b>بررسی اتصال ناموفق بود</b><p>${escapeHtml(error.message)}</p></div>`; }
    finally { btn.disabled = false; btn.textContent = original; }
  }
  async function uploadGitHub(buttonId = 'uploadGitHub') {
    const output = $('mainOutput').value || $('quickOutput').value;
    if (!output.trim()) { toast('ابتدا کانفیگ‌ها را پردازش کن تا خروجی برای انتشار وجود داشته باشد.', 'warning'); return; }
    const config = githubPayload();
    if (!config.github_token) { $('quickGhToken').focus(); $('quickPublishHint').textContent = 'برای آپلود مستقیم، توکن GitHub را در همین صفحه وارد کن. صفحه‌ی دیگری باز نمی‌شود.'; toast('توکن GitHub وارد نشده است؛ آن را در پنل انتشار سریع همین صفحه وارد کن.', 'warning', 6500); return; }
    const btn = $(buttonId); const original = btn.textContent; btn.disabled = true; btn.textContent = 'در حال آپلود مستقیم…';
    $('quickPublishStatus').classList.add('busy'); $('quickPublishStatus').innerHTML = '<i></i> در حال ارسال به GitHub';
    try {
      const res = await api('/api/upload-github', { settings: config, content: output });
      toast(res.message); $('quickPublishStatus').classList.remove('busy'); $('quickPublishStatus').innerHTML = '<i></i> آپلود موفق';
      $('quickPublishHint').textContent = res.message;
      $('githubNotice').innerHTML = `<span>✓</span><div><b>انتشار موفق</b><p>${escapeHtml(res.message)}</p></div>`;
    } catch (error) { $('quickPublishStatus').classList.remove('busy'); $('quickPublishStatus').innerHTML = '<i></i> آپلود ناموفق'; $('quickPublishHint').textContent = error.message; $('githubNotice').innerHTML = `<span>!</span><div><b>انتشار تأیید نشد</b><p>${escapeHtml(error.message)}</p></div>`; toast(error.message, 'error', 8500); }
    finally { btn.disabled = false; btn.textContent = original; }
  }

  function detectGitHubUrl() {
    const raw = $('ghUrl').value.trim();
    try {
      const url = new URL(raw);
      if (url.hostname.toLowerCase() !== 'github.com') throw new Error('آدرس باید از github.com باشد.');
      const parts = url.pathname.split('/').filter(Boolean).map(part => decodeURIComponent(part));
      if (parts.length < 2) throw new Error('آدرس مخزن باید شامل owner/repo باشد.');
      const owner = parts[0]; const repo = parts[1].replace(/\.git$/, ''); let branch = $('ghBranch').value || 'main'; let path = $('ghPath').value || 'Mix.txt';
      if (parts.length >= 4 && ['blob', 'tree'].includes(parts[2])) { branch = parts[3]; path = parts.slice(4).join('/'); if (parts.length > 5) branch = parts.slice(3, -1).length === 1 ? parts[3] : parts[3]; }
      if (parts.length >= 5 && ['blob','tree'].includes(parts[2])) path = parts.slice(4).join('/');
      $('ghRepo').value = `${owner}/${repo}`; $('ghBranch').value = branch; if (path) $('ghPath').value = path;
      toast('مشخصات مخزن از آدرس استخراج شد.');
    } catch (error) { toast(error.message || 'فرمت آدرس GitHub معتبر نیست.', 'error'); }
  }

  function bindEvents() {
    $('optTimestampFormat')?.addEventListener('change', updateTimestampFormatUI);
    $('optTimestampCustom')?.addEventListener('input', () => { if ($('optTimestampFormat').value === 'custom') currentSettings.timestamp_custom = $('optTimestampCustom').value; });
    document.querySelectorAll('[data-page]').forEach(button => button.addEventListener('click', () => goToPage(button.dataset.page)));
    document.querySelectorAll('[data-goto]').forEach(button => button.addEventListener('click', () => goToPage(button.dataset.goto)));
    $('menuToggle').addEventListener('click', () => { $('sidebar').classList.add('open'); $('mobileScrim').classList.add('visible'); });
    $('closeSidebar').addEventListener('click', () => { $('sidebar').classList.remove('open'); $('mobileScrim').classList.remove('visible'); });
    $('mobileScrim').addEventListener('click', () => { $('sidebar').classList.remove('open'); $('mobileScrim').classList.remove('visible'); });
    $('refreshButton').addEventListener('click', async () => { await refreshState(); toast('وضعیت به‌روزرسانی شد.'); });
    $('quickInput').addEventListener('input', () => syncInput('quickInput', 'mainInput'));
    $('mainInput').addEventListener('input', () => syncInput('mainInput', 'quickInput'));
    $('quickPrefix').addEventListener('input', () => { $('optPrefix').value = $('quickPrefix').value; $('setPrefix').value = $('quickPrefix').value; });
    $('quickFlags').addEventListener('change', () => { $('optFlags').checked = $('quickFlags').checked; });
    // Keep equivalent controls in sync so settings, quick processing and the full workbench agree.
    $('optPrefix').addEventListener('input', () => { $('setPrefix').value = $('optPrefix').value; $('quickPrefix').value = $('optPrefix').value; });
    $('setPrefix').addEventListener('input', () => { $('optPrefix').value = $('setPrefix').value; $('quickPrefix').value = $('setPrefix').value; });
    $('optStart').addEventListener('input', () => { $('setStart').value = $('optStart').value; });
    $('setStart').addEventListener('input', () => { $('optStart').value = $('setStart').value; });
    $('optFlags').addEventListener('change', () => { $('quickFlags').checked = $('optFlags').checked; });
    $('optPirate').addEventListener('change', () => { $('setPirate').checked = $('optPirate').checked; });
    $('setPirate').addEventListener('change', () => { $('optPirate').checked = $('setPirate').checked; });
    $('optPreserve').addEventListener('change', () => { $('setPreserve').checked = $('optPreserve').checked; });
    $('setPreserve').addEventListener('change', () => { $('optPreserve').checked = $('setPreserve').checked; });
    $('optDuplicates').addEventListener('change', () => { $('setDuplicates').checked = $('optDuplicates').checked; });
    $('setDuplicates').addEventListener('change', () => { $('optDuplicates').checked = $('setDuplicates').checked; });
    const syncFieldPairs = [['quickGhToken','ghToken'],['quickGhRepo','ghRepo'],['quickGhBranch','ghBranch'],['quickGhPath','ghPath'],['quickGhMode','ghMode'],['quickGhRemember','ghRemember']];
    syncFieldPairs.forEach(([a,b]) => {
      const left = $(a), right = $(b); if (!left || !right) return;
      const assign = (source, target) => { if (source.type === 'checkbox') target.checked = source.checked; else target.value = source.value; };
      left.addEventListener('input', () => assign(left, right)); left.addEventListener('change', () => assign(left, right));
      right.addEventListener('input', () => assign(right, left)); right.addEventListener('change', () => assign(right, left));
    });
    $('optThreads').addEventListener('input', () => { $('setThreads').value = $('optThreads').value; });
    $('setThreads').addEventListener('change', () => { $('optThreads').value = $('setThreads').value; });
    $('optSort').addEventListener('change', () => { $('setSort').value = $('optSort').value; }); $('setSort').addEventListener('change', () => { $('optSort').value = $('setSort').value; });
    $('quickPaste').addEventListener('click', () => pasteTo('quickInput'));
    $('mainPaste').addEventListener('click', () => pasteTo('mainInput'));
    $('quickFile').addEventListener('click', () => selectFile('quickInput'));
    $('mainFile').addEventListener('click', () => selectFile('mainInput'));
    $('quickFetch').addEventListener('click', () => openFetchDialog('quickInput'));
    $('mainFetch').addEventListener('click', () => openFetchDialog('mainInput'));
    $('fetchSubscriptionConfirm').addEventListener('click', fetchSubscription);
    $('urlForm').addEventListener('submit', event => event.preventDefault());
    $('quickClear').addEventListener('click', () => { $('quickInput').value = ''; $('mainInput').value = ''; updateInputCount(); });
    $('clearInput').addEventListener('click', () => { $('mainInput').value = ''; $('quickInput').value = ''; updateInputCount(); toast('ورودی پاک شد.'); });
    $('decodeInput').addEventListener('click', () => {
      const raw = $('mainInput').value; const compact = raw.trim().replace(/\s+/g, '');
      try { const packed = atob(compact.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - compact.length % 4) % 4)); const bytes = Uint8Array.from(packed, ch => ch.charCodeAt(0)); const decoded = new TextDecoder('utf-8').decode(bytes); if (!decoded.includes('://')) throw new Error('متن Base64 حاوی لینک شناخته‌شده نیست.'); $('mainInput').value = decoded; $('quickInput').value = decoded; updateInputCount(); toast('متن Base64 تشخیص داده و decode شد.'); }
      catch (error) { toast(error.message.includes('شناخته') ? error.message : 'متن ورودی Base64 معتبر نیست یا از قبل decode شده است.', 'warning'); }
    });
    $('quickRun').addEventListener('click', () => startProcessing('quickInput', true));
    $('runButton').addEventListener('click', () => startProcessing('mainInput', false));
    $('pauseButton').addEventListener('click', () => controlJob(latestJob?.paused ? 'resume' : 'pause'));
    $('cancelButton').addEventListener('click', () => controlJob('cancel'));
    $('copyOutput').addEventListener('click', () => copyText($('mainOutput').value, 'خروجی کپی شد.'));
    $('quickCopy').addEventListener('click', () => copyText($('quickOutput').value, 'خروجی کپی شد.'));
    $('quickSave').addEventListener('click', () => exportOutput('txt'));
    document.querySelectorAll('[data-export]').forEach(button => button.addEventListener('click', () => exportOutput(button.dataset.export)));
    $('uploadOutput').addEventListener('click', () => uploadGitHub('uploadOutput'));
    $('saveQuickGitHub').addEventListener('click', async () => { const ok = await saveSettings({ includeToken: true, showToast: false }); if (ok) { toast('تنظیمات انتشار سریع ذخیره شد.'); $('quickPublishHint').textContent = 'تنظیمات مقصد ذخیره شد؛ آپلود از همین صفحه انجام می‌شود.'; } });
    $('quickToggleToken').addEventListener('click', () => { const field = $('quickGhToken'); field.type = field.type === 'password' ? 'text' : 'password'; $('quickToggleToken').textContent = field.type === 'password' ? 'نمایش' : 'پنهان'; });
    $('uploadGitHub').addEventListener('click', uploadGitHub); $('testGitHub').addEventListener('click', testGitHub);
    $('detectGitHub').addEventListener('click', detectGitHubUrl); $('toggleToken').addEventListener('click', () => { const field = $('ghToken'); field.type = field.type === 'password' ? 'text' : 'password'; $('toggleToken').textContent = field.type === 'password' ? 'نمایش' : 'پنهان'; });
    $('saveGitHub').addEventListener('click', async () => { const ok = await saveSettings({ includeToken: true }); if (ok) toast('تنظیمات GitHub ذخیره شد.'); });
    $('saveAllSettings').addEventListener('click', async () => { const ok = await saveSettings({ includeToken: true }); if (ok) { $('optPrefix').value = $('setPrefix').value; $('quickPrefix').value = $('setPrefix').value; $('optThreads').value = $('setThreads').value; $('optPirate').checked = $('setPirate').checked; $('optPreserve').checked = $('setPreserve').checked; $('optDuplicates').checked = $('setDuplicates').checked; currentSettings = { ...currentSettings, ...collectSettingsForm(true) }; toast('تمام تنظیمات ذخیره شدند.'); } });
    $('resetOptions').addEventListener('click', () => { populateSettingsForm(DEFAULTS); toast('گزینه‌های محلی به مقادیر پیش‌فرض برگشتند.', 'warning'); });
    $('resultSearch').addEventListener('input', () => { window.clearTimeout(resultSearchTimer); resultSearchTimer = window.setTimeout(() => refreshResults({ resetPage: true }), 220); }); $('statusFilter').addEventListener('change', () => refreshResults({ resetPage: true }));
    $('resultsPrev').addEventListener('click', () => { if (resultPage > 1) { resultPage--; refreshResults(); } }); $('resultsNext').addEventListener('click', () => { if (resultPage < resultPages) { resultPage++; refreshResults(); } });
    $('exportRows').addEventListener('click', async () => {
      try {
        if (STATIC_MODE) {
          const data = await api('/api/export-results.csv');
          downloadBlob('nodeforge-results.csv', data.csv || '', 'text/csv;charset=utf-8');
        } else {
          const response = await fetch('/api/export-results.csv', { headers: { 'X-App-Token': TOKEN, 'Accept': 'text/csv' }, cache: 'no-store' });
          if (!response.ok) { let message = `HTTP ${response.status}`; try { message = (await response.json()).error || message; } catch (_) {} throw new Error(message); }
          const blob = await response.blob(); const url = URL.createObjectURL(blob); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'nodeforge-results.csv'; document.body.appendChild(anchor); anchor.click(); anchor.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1500);
        }
        toast('خروجی CSV کامل آماده شد.');
      } catch (error) { toast(`خروجی جدول ناموفق بود: ${error.message}`, 'error'); }
    });
    $('copyOriginalDetail').addEventListener('click', () => copyText(detailOriginal, 'لینک اصلی کپی شد.'));
    $('copyRenamedDetail').addEventListener('click', () => copyText(detailRenamed, 'لینک خروجی کپی شد.'));
    $('refreshLogs').addEventListener('click', refreshLogs); $('openLogs').addEventListener('click', () => goToPage('activity')); $('copyLogs').addEventListener('click', () => copyText($('diskLogs').textContent, 'گزارش فنی کپی شد.'));
    $('refreshStats').addEventListener('click', async () => { await refreshState(); toast('وضعیت موتور تازه شد.'); });
    $('clearGeoCache').addEventListener('click', async () => {
      if (!window.confirm('کش تشخیص کشور پاک شود؟ نتایج بعدی دوباره از GeoIP پرسیده می‌شوند.')) return;
      try { await api('/api/clear-cache', {}); toast('کش GeoIP پاک شد.'); }
      catch (error) { toast(error.message, 'error'); }
    });
    document.addEventListener('keydown', event => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'enter') { event.preventDefault(); if (document.querySelector('#page-workbench').classList.contains('active')) startProcessing('mainInput', false); else startProcessing('quickInput', true); }
      if (event.key === 'Escape') { $('sidebar').classList.remove('open'); $('mobileScrim').classList.remove('visible'); }
    });
  }

  // Subtle pointer response on cards; omitted on touch devices and reduced-motion setups.
  function setupTilt() {
    if (!window.matchMedia('(hover:hover) and (pointer:fine)').matches || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    document.querySelectorAll('.tilt-card').forEach(card => {
      card.addEventListener('pointermove', event => {
        if (event.pointerType !== 'mouse') return;
        const rect = card.getBoundingClientRect(); const x = (event.clientX - rect.left) / rect.width; const y = (event.clientY - rect.top) / rect.height;
        const max = card.classList.contains('hero-panel') ? 1.4 : 2;
        card.style.transform = `perspective(1100px) rotateX(${(0.5-y)*max}deg) rotateY(${(x-0.5)*max}deg) translateY(-1px)`;
      });
      card.addEventListener('pointerleave', () => { card.style.transform = ''; });
    });
  }

  function setupParticles() {
    const canvas = $('particles'); const ctx = canvas.getContext?.('2d');
    if (!ctx || window.matchMedia('(prefers-reduced-motion: reduce)').matches) { canvas.style.display = 'none'; return; }
    let width = 0, height = 0, points = [], raf = 0; const pointer = { x: -1000, y: -1000 };
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5); width = window.innerWidth; height = window.innerHeight;
      canvas.width = Math.floor(width * dpr); canvas.height = Math.floor(height * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const count = Math.min(42, Math.max(16, Math.floor(width * height / 38000)));
      points = Array.from({ length: count }, () => ({ x: Math.random()*width, y: Math.random()*height, vx: (Math.random()-.5)*.12, vy: (Math.random()-.5)*.12, r: Math.random()*1.25+.3, a: Math.random()*.35+.12 }));
    };
    const draw = () => {
      ctx.clearRect(0,0,width,height);
      for (let i=0;i<points.length;i++) {
        const p=points[i]; p.x+=p.vx; p.y+=p.vy;
        if(p.x<0||p.x>width)p.vx*=-1; if(p.y<0||p.y>height)p.vy*=-1;
        const dx=p.x-pointer.x,dy=p.y-pointer.y,dist=Math.hypot(dx,dy);
        if(dist>1 && dist<115){p.x+=dx/dist*.035;p.y+=dy/dist*.035;}
        ctx.beginPath();ctx.arc(p.x,p.y,p.r,0,Math.PI*2);ctx.fillStyle=`rgba(128,185,255,${p.a})`;ctx.fill();
        for(let j=i+1;j<points.length;j++){const q=points[j],d=Math.hypot(p.x-q.x,p.y-q.y);if(d<95){ctx.beginPath();ctx.moveTo(p.x,p.y);ctx.lineTo(q.x,q.y);ctx.strokeStyle=`rgba(103,155,224,${.07*(1-d/95)})`;ctx.lineWidth=.5;ctx.stroke();}}
      }
      raf=requestAnimationFrame(draw);
    };
    window.addEventListener('resize', resize); window.addEventListener('pointermove', e => { pointer.x=e.clientX;pointer.y=e.clientY; }, { passive: true });
    document.addEventListener('visibilitychange', () => { if(document.hidden) cancelAnimationFrame(raf); else draw(); }); resize(); draw();
  }

  async function initialize() {
    bindEvents(); setupTilt(); setupParticles();
    try {
      const data = await api('/api/state');
      populateSettingsForm(data.settings || DEFAULTS); window.__initialSettingsLoaded = true;
      applyJob(data.job || {}); $('connectionLabel').textContent = STATIC_MODE ? 'موتور مستقل مرورگر فعال است · GitHub Pages' : 'اتصال محلی برقرار است';
      $('quickInput').value = $('mainInput').value; updateInputCount();
      await refreshLogs();
    } catch (error) { toast(`برقراری ارتباط با هسته برنامه ناموفق بود: ${error.message}`, 'error', 8000); $('connectionLabel').textContent = 'نیاز به اتصال'; }
    pollHandle = window.setInterval(refreshState, 1200);
  }
  document.addEventListener('DOMContentLoaded', initialize);
})();

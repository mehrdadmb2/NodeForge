'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { TextEncoder, TextDecoder } = require('node:util');

const ROOT = path.resolve(__dirname, '..');
const workerSource = fs.readFileSync(path.join(ROOT, 'web/nodeforge-worker.js'), 'utf8');
const engineSource = fs.readFileSync(path.join(ROOT, 'web/static-engine.js'), 'utf8');

async function testWorker() {
  const messages = [];
  const self = { location: { href: 'https://example.test/NodeForge/web/nodeforge-worker.js' }, postMessage: m => messages.push(m) };
  const sandbox = {
    self, fetch: async () => ({ ok: true, json: async () => ({ germany: 'DE', iran: 'IR' }) }),
    TextEncoder, TextDecoder, URL, URLSearchParams, AbortSignal, atob, btoa, unescape,
    console, setTimeout, clearTimeout, Intl, Date, Math, Map, Set, Promise,
    Uint8Array, ArrayBuffer, RegExp, String, Number, Array, Object, Error, JSON,
    decodeURIComponent, encodeURIComponent
  };
  vm.createContext(sandbox);
  vm.runInContext(workerSource, sandbox, { filename: 'nodeforge-worker.js' });
  const input = [
    'vless://11111111-1111-4111-8111-111111111111@de.example.com:443?security=tls&type=ws#Germany%20old',
    'vless://22222222-2222-4222-8222-222222222222@ir.example.com:8443?security=reality&type=grpc#Iran%20old',
    'vless://11111111-1111-4111-8111-111111111111@de.example.com:443?security=tls&type=ws#Germany%20old'
  ].join('\n');
  self.onmessage({ data: { type: 'start', input, startedAt: Date.now(), options: {
    prefix: 'NF-', start_num: 7, timestamp_enabled: true, timestamp_format: 'jalali',
    flag_enabled: false, preserve_country: true, remove_duplicates: true, sort_by: 'none'
  } } });
  const deadline = Date.now() + 5000;
  while (!messages.some(m => m.type === 'done' || m.type === 'failed') && Date.now() < deadline) await new Promise(r => setTimeout(r, 10));
  const result = messages.find(m => m.type === 'done');
  assert.ok(result, `Worker failed or timed out: ${JSON.stringify(messages.slice(-2))}`);
  assert.equal(result.rows.length, 3);
  assert.equal(result.stats.renamed, 2);
  assert.equal(result.stats.duplicates, 1);
  const decodedOutput = decodeURIComponent(result.output);
  assert.match(decodedOutput, /🇩🇪 NF-7_1405-09-25/);
  assert.match(decodedOutput, /🇮🇷 NF-8_1405-09-25/);
  assert.equal(result.rows[2].status, 'duplicate');

  const base64Input = Buffer.from('trojan://password@node.example.net:443#legacy').toString('base64');
  const secondMessages = [];
  const secondSelf = { location: self.location, postMessage: m => secondMessages.push(m) };
  const secondSandbox = { ...sandbox, self: secondSelf };
  vm.createContext(secondSandbox);
  vm.runInContext(workerSource, secondSandbox, { filename: 'nodeforge-worker-base64.js' });
  secondSelf.onmessage({ data: { type: 'start', input: base64Input, startedAt: Date.now(), options: { prefix: 'Decoded-', timestamp_enabled: false, flag_enabled: false } } });
  const secondDeadline = Date.now() + 5000;
  while (!secondMessages.some(m => m.type === 'done' || m.type === 'failed') && Date.now() < secondDeadline) await new Promise(r => setTimeout(r, 10));
  const second = secondMessages.find(m => m.type === 'done');
  assert.ok(second, `Base64 input failed: ${JSON.stringify(secondMessages.slice(-2))}`);
  assert.match(second.output, /^trojan:\/\//);
  assert.match(second.output, /#Decoded-0$/);
}

function response(status, data, headers = {}) {
  const body = typeof data === 'string' ? data : JSON.stringify(data);
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: key => headers[String(key).toLowerCase()] || null },
    text: async () => body
  };
}

async function testStaticEngine() {
  const storage = new Map();
  const calls = [];
  let putDone = false;
  let force401 = false;
  let incompletePut = false;
  const blobSha = 'a'.repeat(40);
  const commitSha = 'b'.repeat(40);
  const fakeFetch = async (input, options = {}) => {
    const url = String(input); const method = options.method || 'GET';
    calls.push({ url, method, headers: options.headers || {}, body: options.body });
    if (force401) return response(401, { message: 'Bad credentials' });
    if (url === 'https://api.github.com/user') return response(200, { login: 'test-user' });
    if (url === 'https://api.github.com/repos/owner/repo') return response(200, { private: false, permissions: { push: true } });
    if (url.includes('/branches/main')) return response(200, { name: 'main' });
    if (url.includes('/contents/Mix.txt') && method === 'PUT') {
      putDone = true;
      if (incompletePut) return response(201, { commit: { sha: commitSha, html_url: `https://github.com/owner/repo/commit/${commitSha}` } });
      return response(201, { commit: { sha: commitSha, html_url: `https://github.com/owner/repo/commit/${commitSha}` }, content: { sha: blobSha, path: 'Mix.txt' } });
    }
    if (url.includes('/contents/Mix.txt') && method === 'GET') {
      if (!putDone) return response(404, { message: 'Not Found' });
      return response(200, { sha: blobSha, path: 'Mix.txt', encoding: 'base64', content: Buffer.from('example').toString('base64') });
    }
    return response(404, { message: `Unhandled mock ${method} ${url}` });
  };
  const localStorage = {
    getItem: key => storage.has(key) ? storage.get(key) : null,
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: key => storage.delete(key)
  };
  let spawnedWorker = null;
  function MockWorker() { spawnedWorker=this; this.terminate=()=>{}; this.postMessage=(message)=>{ if(message.type==='start') setTimeout(()=>this.onmessage?.({data:{type:'done',rows:[{status:'success',renamed:'vless://test'}],output:'vless://test',stats:{total:1,renamed:1,failed:0,duplicates:0,unknown:0,geo_unknown:0,geo_skipped:1},message:'done',elapsed:12}}),0); }; }
  const window = { NODEFORGE_VERSION: '6.1.0', NODEFORGE_WORKER_URL: './nodeforge-worker.js' };
  const sandbox = { window, location: { href: 'https://example.test/' }, localStorage, fetch: fakeFetch,
    Worker: MockWorker, TextEncoder, TextDecoder, URL, URLSearchParams, AbortSignal,
    atob, btoa, Date, Math, Map, Set, Promise, Uint8Array, ArrayBuffer, RegExp, String, Number, Array, Object,
    Error, JSON, console, encodeURIComponent, decodeURIComponent };
  vm.createContext(sandbox);
  vm.runInContext(engineSource, sandbox, { filename: 'static-engine.js' });
  const api = window.NodeForgeStatic.api;
  const saved = await api('/api/save-settings', { settings: { github_repo: 'owner/repo', github_path: 'Mix.txt', github_branch: 'main', github_token: 'ghp-secret-test', remember_token: false, upload_mode: 'replace' } });
  assert.equal(saved.ok, true);
  assert.equal([...storage.values()].some(value => String(value).includes('ghp-secret-test')), false, 'PAT must not persist when remember_token is false');
  const upload = await api('/api/upload-github', { settings: { github_repo: 'owner/repo', github_path: 'Mix.txt', github_branch: 'main', github_token: 'ghp-secret-test', upload_mode: 'replace' }, content: 'vless://uuid@host.example:443#Node-1' });
  assert.equal(upload.ok, true);
  assert.match(upload.message, /انتشار و تأیید نهایی شد/);
  assert.ok(calls.some(c => c.method === 'PUT' && c.url.includes('/contents/Mix.txt')));
  assert.ok(calls.some(c => c.method === 'GET' && c.url.includes('/contents/Mix.txt?ref=main') && putDone), 'read-after-write verification must run');
  assert.ok(calls.every(c => c.headers.Authorization === 'Bearer ghp-secret-test' || c.url.includes('/contents') || c.url.includes('/branches') || c.url.includes('/repos')));
  putDone=false; incompletePut=true;
  await assert.rejects(() => api('/api/upload-github', { settings: { github_repo: 'owner/repo', github_path: 'Mix.txt', github_branch: 'main', github_token: 'ghp-secret-test', upload_mode: 'replace' }, content: 'must-not-falsely-succeed' }), /Commit\/Blob|شناسه Commit\/Blob/);
  incompletePut=false;
  await api('/api/process', { input: 'vless://uuid@host.example:443#legacy', options: { prefix:'NF-', flag_enabled:false } });
  await new Promise(resolve=>setTimeout(resolve,10));
  const finished = await api('/api/state');
  assert.ok(finished.job.finished_at, 'Pages UI needs a finished_at marker like the Python engine');
  assert.equal(finished.job.total, 1);
  force401 = true;
  await assert.rejects(() => api('/api/test-github', { settings: { github_repo: 'owner/repo', github_branch: 'main', github_token: 'bad-token' } }), /401/);
}

(async () => {
  await testWorker();
  await testStaticEngine();
  console.log('Browser Worker runtime tests passed.');
  console.log('GitHub Pages settings, direct upload, read-after-write verification, false-success guard, finished state, and 401 diagnostics passed.');
})();

import base64, importlib.util, json, time, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('renamer_app', Path(__file__).parent / 'app.py')
app = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = app
spec.loader.exec_module(app)
assert app.country_code_to_flag('ID') == '🇮🇩'
assert app.country_code_to_flag('??') == ''
assert app.extract_country_flag_from_name('node-id-fast') == '', app.extract_country_flag_from_name('node-id-fast')
assert app.extract_country_flag_from_name('Node-ID-01') == '', app.extract_country_flag_from_name('Node-ID-01')
assert app.extract_country_flag_from_name('Node ID') == '', app.extract_country_flag_from_name('Node ID')
assert app.extract_country_flag_from_name('ID - optimized') == ''
assert app.extract_country_flag_from_name('Indonesia - optimized') == '🇮🇩'
assert app.extract_country_flag_from_name('🇺🇸 US edge') == '🇺🇸'
assert app.extract_host('vless://uuid@edge.example.com:443?security=tls#Node-1') == 'edge.example.com'
assert app.extract_host('trojan://pass@[2001:db8::1]:443#x') == '2001:db8::1'
config = {'v':'2','ps':'old name','add':'node.example.com','port':'443','id':'123'}
vmess = 'vmess://' + base64.b64encode(json.dumps(config).encode()).decode()
assert app.extract_host(vmess) == 'node.example.com'
renamed = app.rename_link(vmess, '🇺🇸 Node-1')
assert app.decode_vmess(renamed)['ps'] == '🇺🇸 Node-1'
assert app.rename_link('vless://u@a.example:443#old', 'Name With Space').endswith('#Name%20With%20Space')
ss = 'ss://' + base64.urlsafe_b64encode(b'aes-128-gcm:password@server.example:8388').decode().rstrip('=')
assert app.extract_host(ss) == 'server.example', app.extract_host(ss)

settings = app.AppSettings()
cache = app.GeoCache()
job = app.JobController(settings, cache)
links = '\n'.join([
  'vless://u1@one.example.com:443#old',
  'vless://u1@one.example.com:443#different-name',
  'vmess://' + base64.b64encode(json.dumps({'add':'two.example.com','ps':'old','id':'abc','port':'443'}).encode()).decode(),
])
opts = dict(app.DEFAULT_SETTINGS)
opts.update({'prefix':'Test-', 'start_num':1, 'flag_enabled':False, 'remove_duplicates':True, 'timestamp_enabled':False})
ok, msg = job.start(links, opts)
assert ok, msg
for _ in range(100):
  snap = job.snapshot(include_output=True, include_results=True)
  if not snap['running']: break
  time.sleep(.05)
assert not snap['running'], snap['message']
assert snap['stats']['renamed'] == 2, snap['stats']
assert snap['stats']['duplicates'] == 1, snap['stats']
assert len(snap['output'].splitlines()) == 2
assert '⚠' not in snap['output']
assert app.UNKNOWN_FLAG in __import__('urllib.parse', fromlist=['unquote']).unquote(snap['output'])
assert 'results' in snap and len(snap['results']) == 3
page = job.query_results(page=1, page_size=2)
assert page['total'] == 3 and len(page['results']) == 2 and page['pages'] == 2
print('Smoke tests passed:', snap['stats'])
# Unknown / non-routable locations must use the pirate flag, never a guessed country.
job2 = app.JobController(settings, cache)
ok, msg = job2.start('vless://uuid@localhost:443#old-id', {**opts, 'prefix':'Unknown-', 'start_num':0, 'flag_enabled':True, 'unknown_flag_enabled':True, 'remove_duplicates':False})
assert ok, msg
for _ in range(100):
  snap2 = job2.snapshot(include_output=True, include_results=True)
  if not snap2['running']: break
  time.sleep(.05)
assert snap2['stats']['renamed'] == 1, snap2['stats']
assert snap2['stats']['unknown'] == 1, snap2['stats']
assert app.UNKNOWN_FLAG in __import__('urllib.parse', fromlist=['unquote']).unquote(snap2['output']), snap2['output']
assert '🇮🇩' not in snap2['output'], snap2['output']
print('Unknown country fallback test passed:', snap2['output'])

# The normal polling snapshot must stay lightweight and omit the large output/results payloads.
light = job.snapshot()
assert 'output' not in light and 'results' not in light
assert light['result_count'] == 3
assert job.get_output()['output'] == snap['output']
filtered = job.query_results(query='one.example.com', page=1, page_size=10)
assert filtered['total'] == 2 and len(filtered['results']) == 2

# Exercise the real GitHub upload payload path without network access.
class FakeUploader(app.GitHubUploader):
    def __init__(self, token, existing='OLD-LINE'):
        super().__init__(token)
        self.existing = existing
        self.put_payload = None
    def _request(self, method, url, payload=None, timeout=15):
        if method == 'GET':
            return 200, {'sha': 'fake-sha', 'encoding': 'base64', 'content': base64.b64encode(self.existing.encode()).decode()}
        self.put_payload = payload
        return 200, {'commit': {'sha': '1234567890abcdef'}}

uploader = FakeUploader('fake-token')
ok, msg = uploader.upload('owner/repo', 'Mix.txt', 'NEW-LINE', 'main', 'prepend')
assert ok, msg
uploaded = base64.b64decode(uploader.put_payload['content']).decode()
assert uploaded == 'NEW-LINE\nOLD-LINE', uploaded
print('Lightweight polling and direct GitHub upload payload tests passed.')

# Integration check: auth is enforced and polling endpoints do not include large payloads.
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import threading
server = ThreadingHTTPServer(('127.0.0.1', 0), app.RequestHandler)
app.SERVER = server
server_thread = threading.Thread(target=server.serve_forever, daemon=True)
server_thread.start()
base = f'http://127.0.0.1:{server.server_port}'
try:
    try:
        urlopen(Request(base + '/api/state'), timeout=3)
        raise AssertionError('The state endpoint should reject a request without the session token.')
    except HTTPError as exc:
        assert exc.code == 403
    headers = {'X-App-Token': app.APP_TOKEN}
    with urlopen(Request(base + '/api/state', headers=headers), timeout=3) as response:
        state_data = json.loads(response.read())
    assert state_data['ok'] and 'output' not in state_data['job'] and 'results' not in state_data['job']
    with urlopen(Request(base + '/api/output', headers=headers), timeout=3) as response:
        output_data = json.loads(response.read())
    assert output_data['ok'] and output_data['output'] == ''
    with urlopen(Request(base + '/api/results', headers=headers), timeout=3) as response:
        results_data = json.loads(response.read())
    assert results_data['ok'] and results_data['total'] == 0
    with urlopen(Request(base + '/api/export-results.csv', headers=headers), timeout=3) as response:
        csv_data = response.read().decode('utf-8-sig')
    assert csv_data.startswith('index,protocol,old_name')
    print('Local API security and lightweight endpoints passed.')
finally:
    server.shutdown()
    server.server_close()

# Legacy v5.0 settings migrate once and preserve the no-token-by-default policy.
from tempfile import TemporaryDirectory
old_config_path = app.CONFIG_PATH
try:
    with TemporaryDirectory() as tmpdir:
        app.CONFIG_PATH = Path(tmpdir) / 'config.json'
        app.CONFIG_PATH.write_text(json.dumps({'prefix': 'Old-', 'flag_enabled': False, 'preserve_country': False, 'max_threads': 5, 'github_token': 'should-not-load'}), encoding='utf-8')
        migrated = app.AppSettings()
        assert migrated.get('flag_enabled') is True
        assert migrated.get('preserve_country') is True
        assert migrated.get('max_threads') == 8
        persisted = json.loads(app.CONFIG_PATH.read_text(encoding='utf-8'))
        assert persisted['settings_schema'] == 2
        assert persisted['github_token'] == ''
finally:
    app.CONFIG_PATH = old_config_path
print('Legacy settings migration test passed.')

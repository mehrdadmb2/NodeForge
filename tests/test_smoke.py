import base64, importlib.util, json, time, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('renamer_app', Path(__file__).resolve().parents[1] / 'app.py')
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
assert app.UNKNOWN_FLAG not in __import__('urllib.parse', fromlist=['unquote']).unquote(snap['output'])
assert snap['stats']['unknown'] == 0
assert snap['stats']['geo_enabled'] is False
assert snap['stats']['geo_skipped'] == 2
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
            return 200, {'sha': 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'path': 'Mix.txt', 'encoding': 'base64', 'content': base64.b64encode(self.existing.encode()).decode()}
        self.put_payload = payload
        return 200, {'commit': {'sha': '1234567890123456789012345678901234567890', 'html_url': 'https://github.com/owner/repo/commit/1234567890'}, 'content': {'sha': 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'path': 'Mix.txt'}}

uploader = FakeUploader('fake-token')
ok, msg = uploader.upload('owner/repo', 'Mix.txt', 'NEW-LINE', 'main', 'prepend')
assert ok, msg
uploaded = base64.b64decode(uploader.put_payload['content']).decode()
assert uploaded == 'NEW-LINE\nOLD-LINE', uploaded
print('Lightweight polling and direct GitHub upload payload tests passed.')

# Large existing files must be read through the authenticated Git Blobs API,
# never treated as empty and never fetched from an arbitrary download_url host.
class LargeBlobUploader(app.GitHubUploader):
    def __init__(self, token):
        super().__init__(token)
        self.calls = []
        self.put_payload = None
    def _request(self, method, url, payload=None, timeout=15, accept="application/vnd.github+json"):
        self.calls.append((method, url, accept))
        if url.endswith('/repos/owner/repo'):
            return 200, {'permissions': {'push': True}}
        if '/branches/main' in url:
            return 200, {'name': 'main'}
        if '/contents/Mix.txt?ref=main' in url and method == 'GET' and self.put_payload is None:
            return 200, {'sha': 'c' * 40, 'path': 'Mix.txt', 'encoding': 'none', 'content': '', 'size': 1_100_000, 'download_url': 'https://unsafe-example.test/old.txt'}
        if '/git/blobs/' in url and method == 'GET':
            assert url.startswith('https://api.github.com/'), url
            assert 'application/vnd.github.raw' in accept, accept
            return 200, 'OLD-LARGE-FILE'
        if '/contents/Mix.txt' in url and method == 'PUT':
            self.put_payload = payload
            return 200, {'commit': {'sha': 'd' * 40}, 'content': {'sha': 'e' * 40, 'path': 'Mix.txt'}}
        if '/contents/Mix.txt?ref=main' in url and method == 'GET':
            return 200, {'sha': 'e' * 40, 'path': 'Mix.txt'}
        raise AssertionError((method, url, accept))

large_uploader = LargeBlobUploader('fake-token')
ok_large, msg_large = large_uploader.upload('owner/repo', 'Mix.txt', 'NEW-LINE', 'main', 'append')
assert ok_large, msg_large
large_content = base64.b64decode(large_uploader.put_payload['content']).decode()
assert large_content == 'OLD-LARGE-FILE\nNEW-LINE', large_content
assert any('/git/blobs/' in url for _, url, _ in large_uploader.calls)
assert not any('unsafe-example.test' in url for _, url, _ in large_uploader.calls)
print('Large GitHub Blob read and append integrity test passed.')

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

# Legacy v6.0.0 settings migrate once: GeoIP is forcibly opt-in and tokens are cleared.
from tempfile import TemporaryDirectory
old_config_path = app.CONFIG_PATH
try:
    with TemporaryDirectory() as tmpdir:
        app.CONFIG_PATH = Path(tmpdir) / 'config.json'
        app.CONFIG_PATH.write_text(json.dumps({'prefix': 'Old-', 'settings_schema': 3, 'flag_enabled': True, 'unknown_flag_enabled': True, 'preserve_country': False, 'max_threads': 5, 'github_token': 'should-not-load'}), encoding='utf-8')
        migrated = app.AppSettings()
        assert migrated.get('flag_enabled') is False
        assert migrated.get('unknown_flag_enabled') is False
        assert migrated.get('preserve_country') is False
        assert migrated.get('max_threads') == 5
        persisted = json.loads(app.CONFIG_PATH.read_text(encoding='utf-8'))
        assert persisted['settings_schema'] == 4
        assert persisted['github_token'] == ''
finally:
    app.CONFIG_PATH = old_config_path
print('Legacy settings migration test passed.')


# v6 protocol/scenario recognition tests: these fixtures are synthetic and offline.
assert app.protocol_from_link("vless://uuid@example.test:443?type=xhttp&security=reality") == "VLESS"
scenario = app.analyze_connection_scenario(
    "vless://uuid@example.test:443?encryption=none&flow=xtls-rprx-vision&security=reality&"
    "type=xhttp&mode=packet-up&alpn=h2%2Chttp%2F1.1"
)
assert scenario["transport"] == "XHTTP", scenario
assert scenario["security"] == "REALITY", scenario
assert scenario["flow"] == "xtls-rprx-vision", scenario
assert "ALPN:h2/http/1.1" in scenario["scenario"], scenario

scheme_expectations = {
    "hysteria2": "Hysteria2", "hy2": "Hysteria2", "shadowtls": "ShadowTLS",
    "anytls": "AnyTLS", "snell": "Snell", "mieru": "Mieru", "brook": "Brook",
    "naive": "NaiveProxy", "juicity": "Juicity", "wg": "WireGuard",
    "ssr": "ShadowsocksR", "trojan-go": "Trojan-Go", "socks4a": "SOCKS4a",
    "httpconnect": "HTTP CONNECT", "outline": "Outline", "shadowsocks": "Shadowsocks"
}
for scheme, label in scheme_expectations.items():
    assert app.protocol_from_link(f"{scheme}://user@example.test:443") == label

# Country catalog resolves all 249 alpha-2 codes and their long-form names offline.
assert app.country_code_to_flag("US") == "🇺🇸"
assert app.country_code_to_flag("GB") == "🇬🇧"
assert app.extract_country_flag_from_name("Dedicated node — Republic of Türkiye") == "🇹🇷"
assert app.extract_country_flag_from_name("Node for the United States of America") == "🇺🇸"
assert app.extract_country_flag_from_name("Node-ID-02") == ""
assert app.DEFAULT_SETTINGS["flag_enabled"] is False
assert app.DEFAULT_SETTINGS["unknown_flag_enabled"] is False

# Rename round-trip preserves all connection metadata, replacing only the display label.
xhttp_link = (
    "vless://652c1a22-1b2a-42f0-8b01-16de5ca99da3@edge.example:443?"
    "encryption=none&flow=xtls-rprx-vision&security=reality&sni=cloudflare.com&"
    "fp=chrome&pbk=public-key&sid=abcd&type=xhttp&host=edge.example&path=%2Fapi&mode=packet-up"
    "#old"
)
renamed_xhttp = app.rename_link(xhttp_link, "🇺🇸 NodeForge-99")
assert "flow=xtls-rprx-vision" in renamed_xhttp
assert "security=reality" in renamed_xhttp
assert "type=xhttp" in renamed_xhttp
assert __import__('urllib.parse', fromlist=['unquote']).unquote(renamed_xhttp.split("#",1)[1]) == "🇺🇸 NodeForge-99"

# VMess has a JSON tag rather than a URI fragment.
vmess_payload = {'v':'2','ps':'legacy','add':'203.0.113.5','port':'443','id':'uuid','net':'ws','tls':'tls'}
vmess_sample = 'vmess://' + base64.b64encode(json.dumps(vmess_payload).encode()).decode()
renamed_vmess = app.rename_link(vmess_sample, "NodeForge-100")
assert app.decode_vmess(renamed_vmess)["ps"] == "NodeForge-100"
assert app.decode_vmess(renamed_vmess)["net"] == "ws"
print("NodeForge v6 scenario, protocol-family, and expanded country-catalog tests passed.")


# v6.0.1: GeoIP migration/defaults, no false unknown-country counts, and extended share-link extraction.
assert app.DEFAULT_SETTINGS["settings_schema"] == 4
cleaned, bad_lines = app.extract_config_links(
    "1. `vless://u@one.example:443?type=xhttp#one`\n"
    "- trojan://secret@two.example:443#two,\n"
    "Mixed sources: ss://Y2hhY2hhMjAtaWV0Zi1wb2x5MTMwNTpwYXNz@three.example:8388#three"
)
assert len(cleaned) == 3, cleaned
assert bad_lines == 0, bad_lines
assert app.protocol_from_link("unknownproto://user@host:1") == "Other (UNKNOWNPROTO)"
scenario_reality_implicit = app.analyze_connection_scenario(
    "vless://uuid@reality.example:443?pbk=publickey&sid=abcd&sni=front.example&type=tcp"
)
assert scenario_reality_implicit["security"] == "REALITY", scenario_reality_implicit
scenario_xhttp_extra = app.analyze_connection_scenario(
    "vless://uuid@xhttp.example:443?security=tls&type=xhttp&extra=%7B%22mode%22%3A%22packet-up%22%7D"
)
assert scenario_xhttp_extra["transport"] == "XHTTP", scenario_xhttp_extra
assert scenario_xhttp_extra["mode"] == "packet-up", scenario_xhttp_extra
scenario_grpc = app.analyze_connection_scenario(
    "vless://uuid@grpc.example:443?type=grpc&serviceName=proxy.Service&mode=gun&security=tls"
)
assert "Service:proxy.Service" in scenario_grpc["scenario"], scenario_grpc

# GeoIP off by default: preserve explicit names, but never add pirate markers or count misses.
job3 = app.JobController(settings, cache)
test_geo_off = "\n".join([
    "vless://uuid@a.example:443#🇩🇪 old-label",
    "vless://uuid@b.example:443#plain-label",
])
ok, msg = job3.start(test_geo_off, {
    **opts, "prefix":"GeoOff-", "flag_enabled":False,
    "unknown_flag_enabled":True, "preserve_country":True, "remove_duplicates":False
})
assert ok, msg
for _ in range(100):
    snap3 = job3.snapshot(include_output=True, include_results=True)
    if not snap3["running"]:
        break
    time.sleep(.05)
assert snap3["stats"]["renamed"] == 2, snap3["stats"]
assert snap3["stats"]["geo_enabled"] is False
assert snap3["stats"]["geo_unknown"] == 0 and snap3["stats"]["unknown"] == 0, snap3["stats"]
decoded_output = __import__('urllib.parse', fromlist=['unquote']).unquote(snap3["output"])
assert "🇩🇪" in decoded_output
assert app.UNKNOWN_FLAG not in decoded_output
print("GeoIP opt-in, parser robustness and expanded scenario tests passed.")


# Shadowsocks cipher visibility and SSR's nested Base64 remarks format.
ss_v2 = "ss://YWVzLTI1Ni1nY206cGFzc3dvcmQ@ss.example:8388#old"
assert app.analyze_connection_scenario(ss_v2)["cipher"] == "aes-256-gcm"
ssr_remarks = base64.urlsafe_b64encode("old SSR name".encode()).decode().rstrip("=")
ssr_payload = f"ssr.example:443:origin:aes-128-cfb:plain:cGFzcw==/?remarks={ssr_remarks}&group=Z3JvdXA"
ssr_link = "ssr://" + base64.urlsafe_b64encode(ssr_payload.encode()).decode().rstrip("=")
assert app.extract_host(ssr_link) == "ssr.example"
assert app.extract_old_name(ssr_link) == "old SSR name"
ssr_renamed = app.rename_link(ssr_link, "NodeForge SSR")
assert app.extract_old_name(ssr_renamed) == "NodeForge SSR"
assert app.decode_ssr(ssr_renamed)["params"]["group"] == "Z3JvdXA"
assert "Cipher:aes-128-cfb" in app.analyze_connection_scenario(ssr_link)["scenario"]
print("Shadowsocks cipher and SSR round-trip tests passed.")

future_sub = base64.urlsafe_b64encode(b"futureproxy://user@example.test:4242#opaque").decode().rstrip("=")
assert app.normalize_subscription_text(future_sub) == "futureproxy://user@example.test:4242#opaque"
assert app.extract_host("futureproxy://user@example.test:4242#opaque") == "example.test"
print("Forward-compatible Base64 subscription scheme test passed.")


# Timestamp formatting supports Unix seconds/milliseconds, ISO and Jalali formats.
from datetime import datetime, timezone
known_time = datetime(2026, 12, 16, 21, 45, 30, tzinfo=timezone.utc)
assert app.format_timestamp('unix', known_time) == str(int(known_time.timestamp()))
assert app.format_timestamp('unix_ms', known_time) == str(int(known_time.timestamp() * 1000))
assert app.format_timestamp('%Y-%m-%d_%H-%M-%S', known_time) == '2026-12-16_21-45-30'
assert app.format_timestamp('jalali', known_time) == '1405-09-25', app.format_timestamp('jalali', known_time)
assert app.format_timestamp('jalali_compact', known_time).startswith('14050925_')
assert app.format_timestamp('%w_%u', known_time) == '3_3'
print('Expanded date/time formats passed.')

# A GitHub 2xx without Commit/Blob identifiers must never be treated as an upload success.
class IncompleteUploadResponse(FakeUploader):
    def _request(self, method, url, payload=None, timeout=15):
        if method == 'GET':
            return 200, {'sha': 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', 'path': 'Mix.txt', 'encoding': 'base64', 'content': base64.b64encode(self.existing.encode()).decode()}
        self.put_payload = payload
        return 200, {'commit': {'sha': '1234567890abcdef'}}

ok_incomplete, msg_incomplete = IncompleteUploadResponse('fake-token').upload('owner/repo', 'Mix.txt', 'NEW-LINE', 'main', 'replace')
assert not ok_incomplete and 'not provide verifiable' in msg_incomplete.lower(), msg_incomplete
print('GitHub false-success guard passed.')

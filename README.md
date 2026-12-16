# NodeForge 6.1.0 — Universal Config Studio

A multi-protocol configuration parser, renamer, inspector and GitHub publisher. NodeForge offers two operating modes: a full static browser application for GitHub Pages and a local Python application for desktop use.

## What is included

- VMess, VLESS, Trojan/Trojan-Go, Shadowsocks/ShadowsocksR, SOCKS, HTTP(S), SSH, WireGuard, Hysteria/Hysteria2, TUIC, AnyTLS, ShadowTLS, Snell, Mieru, Brook, NaiveProxy, Juicity and forward-compatible generic URI schemes.
- Scenario metadata: TCP, WebSocket, gRPC, XHTTP/SplitHTTP, HTTP Upgrade, HTTP/2, mKCP, QUIC, TLS, REALITY, flow, mode, header type, cipher and ALPN.
- Country-label preservation, optional GeoIP lookup, duplicate filtering, protocol filters, sorting, result search, pause/resume/cancel and TXT/CSV/JSON exports.
- Date/time naming presets: Gregorian and Jalali, local/UTC ISO-8601, Unix seconds/milliseconds, 12/24-hour time, weekday, ordinal day and custom strftime patterns (including `%w` and `%u` weekday tokens).
- GitHub Contents API publishing with Replace, Prepend and Append modes. Commit and file SHA values are verified, followed by a read-after-write check.

## GitHub Pages — full browser application

The repository root `index.html` and `docs/index.html` are complete interactive workbenches, not landing pages. GitHub Pages uses a dedicated JavaScript engine (`web/static-engine.js`) and a Web Worker (`web/nodeforge-worker.js`); Python is not required on Pages. Processing runs in the browser and does not send configuration links to a NodeForge backend. The same responsive interface works in modern desktop, tablet and mobile browsers.

To publish, open **Settings → Pages** and set **Source** to **GitHub Actions**. The `pages.yml` workflow deploys the root workbench.

### GitHub publishing from Pages

The browser communicates directly with `api.github.com`. Create a Fine-grained Personal Access Token restricted to the destination repository, with **Contents: Read and write** and **Metadata: Read**. Enter the token in the GitHub panel or quick-publish panel. It remains in the current page session unless the explicit **Remember token** option is enabled. Remembered credentials are stored in that browser's local storage; do not enable this on shared devices. The token is not embedded in the site, sent to a NodeForge server, or committed to the repository.

A success message is shown only when GitHub returns valid Commit and Blob SHAs and a subsequent GET confirms the expected file path and Blob SHA. HTTP 401, 403, 404, 409 and 422 responses produce distinct diagnostic messages. Branch protection or organization policy may still require a pull request.

### Browser limitations

- Subscription URLs can only be fetched when the provider permits browser CORS requests. When blocked, download the subscription file and use the file picker or paste its contents.
- GeoIP is optional and best-effort. When enabled, public host IPs may be sent to external DNS/GeoIP providers; configuration credentials and full URI strings are not sent to GeoIP services. Provider CORS, network filtering or rate limits can prevent a country result.
- A modern browser with Web Worker, Fetch, TextEncoder and local storage support is required for the Pages workbench. GitHub publishing requires an Internet connection.

## Local desktop / Python mode

Python 3.10+ is required. Run:

```powershell
py -3 app.py
```

Or on Windows:

```powershell
.\run_windows.bat
```

The local server binds to `127.0.0.1`. Optional `pywebview` opens a dedicated desktop window; otherwise NodeForge opens in the default browser. The Python engine remains available for local workflows and release builds.

## Tests

```powershell
py -3 tests/test_smoke.py
node tests/test_browser_runtime.cjs
```

The Python smoke suite and Node-based browser-runtime regression suite run in GitHub Actions. The browser test suite uses mocked GitHub responses; it verifies request logic and error handling but does not replace a live-token test against a real repository.

## Automated releases

`.github/workflows/release.yml` tests the source, increments the patch version when the current tag already exists, builds Windows executables and publishes the Python entry point, HTML UI bundle, Python bundle and source ZIP to a GitHub Release.

## Privacy and security

Never commit `config.json`, `geo_cache.json`, logs, access tokens, subscription contents or real user configurations. Revoke any previously exposed token and create a new least-privilege token. GeoIP is disabled by default.

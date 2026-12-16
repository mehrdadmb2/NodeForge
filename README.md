# NodeForge 6.0.1

**Universal Config Studio** — local-first multi-protocol configuration parser, renamer and publisher.

NodeForge keeps one canonical Python engine and one shared HTML/CSS/JavaScript interface for both browser and desktop modes.

- Multi-protocol URI support: VMess, VLESS, Trojan/Trojan-Go, Shadowsocks/ShadowsocksR, SOCKS, HTTP(S), SSH, WireGuard, Hysteria/Hysteria2, TUIC, AnyTLS, ShadowTLS, Snell, Mieru, Brook, NaiveProxy, Juicity and forward-compatible generic URI schemes.
- Scenario-aware metadata: TCP, WebSocket, gRPC, XHTTP/SplitHTTP, HTTP Upgrade, HTTP/2, mKCP, QUIC, TLS, REALITY, flow, mode, header type and ALPN.
- Full ISO country/territory-name matching, existing-label flag preservation, multi-provider GeoIP fallback and local cache.
- Duplicate filtering, protocol filtering, sorting, preview/results search, pause/resume/cancel, CSV export, subscription fetching and GitHub upload.
- Local-only HTTP API with a per-run session token.
- Automated Windows one-file builds and versioned GitHub Releases.

## Quick start

```powershell
py -3 app.py
```

Python 3.10+ required. Optional `pywebview` opens a dedicated desktop window; otherwise the default browser is used.

See [README_FA.md](README_FA.md) for the complete Persian guide, setup instructions, country-detection limitations, security notes and release details.

## Automated releases

Push to `main` to run `.github/workflows/release.yml`. It uses the baseline `VERSION` on the first release and increments the patch version on subsequent releases, tests the source, builds `NodeForge-Desktop.exe` and `NodeForge-Web.exe` on Windows, then publishes both executables, the Python entry point, HTML UI bundle, runnable Python bundle and source ZIP to a versioned GitHub Release.

## Privacy and security

Never commit `config.json`, `geo_cache.json`, logs, credentials, subscription contents or real user configurations. A token found in a previous version's configuration must be revoked and replaced; this release clears credentials during migration.


### GeoIP privacy default (v6.0.1)
GeoIP country resolution is disabled by default. It runs only after the user enables it; without GeoIP, existing country labels may be preserved but no remote lookup is made and no unresolved-country count is generated.

\n## GitHub Pages\n\nThe repository now includes a valid static Pages entry point at both `/index.html` (repository root) and `/docs/index.html`. Both locations contain the same landing/download portal and use relative asset paths. The `pages.yml` workflow deploys the repository using GitHub Actions. In **Settings → Pages**, set **Source** to **GitHub Actions**.\n\nGitHub Pages cannot host the Python engine or its local HTTP API. The Pages site is therefore a static landing and download portal; the interactive workbench runs locally through `app.py` or the Windows executable.\n
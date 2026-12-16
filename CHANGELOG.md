## 6.1.0 — 2026-12-16
- GitHub Pages is now a full browser workbench, not a landing/download page. The same responsive UI runs on desktop, tablet and mobile browsers.
- Added a dedicated Web Worker processing engine for Pages: parsing, renaming, deduplication, protocol metadata, filtering, sorting, results and export run off the UI thread.
- Added direct browser-to-GitHub Contents API publishing with token validation, repository/branch permission checks, commit/blob SHA validation and read-after-write verification. False-positive upload success is no longer accepted.
- Existing GitHub files are preserved for Append/Prepend; large existing blobs are read through the Git Blobs raw endpoint rather than silently treated as empty.
- Reduced Python processing overhead with cached immutable parsing results, one timestamp per batch and throttled progress updates.
- Expanded date/time presets: local/UTC ISO-8601, Unix seconds/milliseconds, 12/24-hour time, weekday, ordinal day, Jalali date/date-time/compact and custom strftime patterns.
- Aligned Pages and Python runtime status/statistics, added reliable finished-state reporting, tightened final-size and existing-Blob SHA guards, and expanded portable `%w` / `%u` custom weekday tokens.
- Added automated browser-runtime tests for worker processing, Base64 input, timestamp naming, duplicate filtering, direct GitHub publishing, verification, false-success prevention and HTTP 401 handling.

# Changelog

## 6.0.1 — 2026-12-16
- GeoIP is now opt-in and disabled by default for new installs and migrated v6.0.0 profiles.
- Unknown-country counters are separate from parsing/rename success; disabling GeoIP no longer increments unknown-country counts or adds pirate flags.
- UI labels explicitly say "GeoIP country not found" to avoid confusing unresolved country metadata with invalid configuration links.
- Expanded URI scheme labels and connection-scenario parsing for XHTTP/SplitHTTP, HTTP Upgrade, QUIC/TUIC/Hysteria, gRPC service metadata, and Reality links that omit `security=reality` but include public-key metadata.
- Settings schema migrated to version 4; previous defaults are corrected once without overwriting subsequent user choices.


## 6.0.0 — Unified NodeForge architecture

- Consolidated old Tkinter/Ver-2/ver-3/standalone HTML generations into one maintained project tree.
- Kept the v3 processing engine and shared responsive HTML UI as the canonical runtime.
- Expanded recognized URI families, including ShadowTLS, Snell, Mieru, Brook, NaiveProxy and Juicity.
- Added transport/security scenario parsing for TCP, WS, gRPC, XHTTP/SplitHTTP, HTTP Upgrade, HTTP/2, mKCP, QUIC, TLS, REALITY, flow, mode, header type and ALPN.
- Added a full offline ISO country/territory-name catalog and GeoIP fallback providers.
- Enabled country detection by default and added schema-3 settings migration.
- Removed the previously committed credential-bearing config file; migration clears legacy tokens.
- Added a generated hero visual, NodeForge mark, favicon, and motion-enhanced hero treatment.
- Added Python/browser launch modes, PyInstaller one-file Windows build jobs, semantic patch versioning and automated GitHub Releases.
- Added offline parser, scenario, country and security smoke tests.

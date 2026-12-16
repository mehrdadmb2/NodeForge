# V2Ray / Xray Config Renamer Pro v5.1.0

A redesigned local-first V2Ray/Xray config renamer with a responsive HTML/CSS/JavaScript UI and a Python backend. See [README_FA.md](README_FA.md) for the complete Persian setup and usage guide.

## Quick start (Windows)

1. Extract the ZIP without changing the `web` folder structure.
2. Install Python 3.10+ and enable **Add Python to PATH**.
3. Run `run_windows.bat`.
4. The app uses an optional pywebview desktop window if available; otherwise it opens in the default browser. Keep the terminal open while the app is running.

No third-party Python packages are mandatory. An optional native window can be enabled with `py -3 -m pip install pywebview`.

## Highlights

- Responsive glassmorphism UI with lightweight ambient motion and pointer reactions.
- Operational workbench as the startup page: processing options, live progress, pause/resume/cancel, output, direct GitHub publish and full result inspection are available without navigating away. Results are searchable across the full set and paginated.
- VMess, VLESS, Trojan, Shadowsocks, SOCKS, HTTP(S), SSH, WireGuard, Hysteria, Hysteria2, TUIC, gRPC, QUIC and AnyTLS.
- Text/file/clipboard/subscription input; TXT, CSV and JSON exports.
- Direct GitHub Contents API publishing from the main workbench with replace, prepend and append modes.
- Safer GeoIP parsing: ambiguous `ID` labels are not guessed as Indonesia, valid ISO country codes are checked, and unknown entries receive 🏴‍☠️ in the final generated name when enabled, whether GeoIP is enabled or fails.
- Local-only server bound to `127.0.0.1`, daily logs, expiring GeoIP cache and opt-in token persistence.

For GeoIP privacy details, legacy settings migration, and troubleshooting, consult `README_FA.md`.

from __future__ import annotations
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
version_file = root / "VERSION"
app_file = root / "app.py"
current = version_file.read_text(encoding="utf-8").strip()
match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", current)
if not match:
    raise SystemExit(f"Invalid semantic version in VERSION: {current!r}")
major, minor, patch = map(int, match.groups())
new = f"{major}.{minor}.{patch + 1}"
source = app_file.read_text(encoding="utf-8")
source, count = re.subn(r'^VERSION = "[^"]+"$', f'VERSION = "{new}"', source, count=1, flags=re.M)
if count != 1:
    raise SystemExit("Could not update VERSION constant in app.py")
app_file.write_text(source, encoding="utf-8")
version_file.write_text(new + "\n", encoding="utf-8")
print(new)

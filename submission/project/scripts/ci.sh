#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m compileall -q app
python3 -m pytest

python3 - <<'PY'
import pathlib
import re

html = pathlib.Path("web/index.html").read_text(encoding="utf-8")
scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
pathlib.Path("/tmp/app.js").write_text("\n".join(scripts), encoding="utf-8")
PY

node --check /tmp/app.js
echo "CI OK"
#!/bin/bash
set -eu
cd "$(dirname "$0")"
for py in "${VIRTUAL_ENV:-.venv}/bin/python3" "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3" python3; do
    if "$py" -c "import reportlab" 2>/dev/null; then
        exec "$py" export_pdf.py "$@"
    fi
done
echo '需要 ReportLab。请在项目目录运行以下命令后重试。' >&2
echo 'python3 -m venv .venv && .venv/bin/python3 -m pip install reportlab' >&2
exit 1

#!/usr/bin/env bash
# Run the Python test suite (backend/ + database/) after verifying the
# development dependencies (backend/api_service/requirements-dev.txt:
# pytest, httpx and the runtime pins openpyxl + mysql-connector-python).
# Arguments pass through to pytest, e.g.: scripts/run_tests.sh -q -k weekly
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$ROOT/.venv/bin/python"
[ -x "$PYTHON" ] || { echo '[ ] Project Python environment missing. Follow backend/api_service/backend_API_setup.md.' >&2; exit 1; }

for package in pytest httpx openpyxl mysql.connector; do
  if ! "$PYTHON" -c "import $package" 2>/dev/null; then
    echo "[ ] Python package missing in .venv: $package. Run: .venv/bin/python -m pip install -r backend/api_service/requirements-dev.txt" >&2
    exit 1
  fi
done

cd "$ROOT"
exec "$PYTHON" -m pytest backend database "$@"

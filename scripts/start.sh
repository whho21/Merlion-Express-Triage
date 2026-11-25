#!/usr/bin/env bash
# macOS and WSL: always use this checkout's POSIX virtual environment.
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"

# [guard] Every active key in .env.example must also exist as an active line in .env
# (a commented-out key in either file does not count). Values may be empty where allowed.
check_env_consistency() {
  local example="$PROJECT_DIR/.env.example" env="$PROJECT_DIR/.env" key missing=0
  if [[ ! -f "$example" ]]; then
    printf '[❌ ] .env.example is missing from the project root.\n' >&2
    exit 1
  fi
  if [[ ! -f "$env" ]]; then
    printf '[❌ ] .env is missing. Copy .env.example to .env and fill it in (never commit .env).\n' >&2
    exit 1
  fi
  while IFS= read -r key; do
    key="${key%%[[:space:]]*}"
    [[ -z "$key" ]] && continue
    if [[ ! "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      printf '[❌ ] Unexpected key in .env.example: %s\n' "$key" >&2
      missing=1
      continue
    fi
    if ! grep -Eq "^[[:space:]]*${key}=" "$env"; then
      printf '[❌ ] .env is missing the active key: %s (present in .env.example)\n' "$key" >&2
      missing=1
    fi
  done < <(tr -d '\r' < "$example" | grep -vE '^[[:space:]]*(#|$)' | sed 's/=.*//' | sed 's/^[[:space:]]*//')
  if [[ "$missing" -ne 0 ]]; then
    printf '    Add the missing keys to .env (values may stay empty where allowed), then rerun.\n' >&2
    exit 1
  fi
}

check_env_consistency

PYTHON="$PROJECT_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  printf '[❌ ] Project Python environment missing. Follow backend/api_service/backend_API_setup.md.\n' >&2
  exit 1
fi

# [bound] database/*.md guides (case_log_loader.md) require these packages in the
# checkout's venv: openpyxl (workbook loaders) and mysql-connector-python (MySQL).
for package in openpyxl mysql.connector; do
  if ! "$PYTHON" -c "import $package" 2>/dev/null; then
    printf '[❌ ] Python package missing in .venv: %s. Run: .venv/bin/python -m pip install openpyxl mysql-connector-python\n' "$package" >&2
    exit 1
  fi
done

# [honest] backend/unstructured/requirements.txt (faiss-cpu, numpy) is OPTIONAL:
# without them semantic search degrades to the keyword fallback and /api/health
# reports semantic_retrieval=false — a valid state, so their absence warns
# instead of blocking startup.
for package in faiss numpy; do
  if ! "$PYTHON" -c "import $package" 2>/dev/null; then
    printf '[❗️] %s not installed — semantic retrieval disabled, search falls back to keyword ranking (optional: .venv/bin/python -m pip install -r backend/unstructured/requirements.txt)\n' "$package" >&2
  fi
done

# Default to live SQL-backed data. An explicit --frontend-mode from the caller
# wins, because argparse keeps the last occurrence (e.g. --frontend-mode demo).
exec "$PYTHON" "$SCRIPT_DIR/start_services.py" --frontend-mode live "$@"

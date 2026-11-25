# Service scripts

Run commands from `team2_merlion_express/`. First follow the [backend setup guide](../backend/api_service/backend_API_setup.md) to install Python/frontend dependencies and prepare local MySQL or Docker.

| Script | Usage | Description |
|---|---|---|
| [start.sh](start.sh) | `scripts/start.sh` | macOS, Linux and WSL launcher using the project's `.venv/bin/python`. Checks prerequisites, then reuses local MySQL or starts Docker MySQL, followed by the API and React/Vite. |
| [start.ps1](start.ps1) | `.\scripts\start.ps1` (Windows PowerShell 5.1/7: `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`) | Windows launcher using `.venv\Scripts\python.exe`. Runs the same launcher-level checks as the Bash launcher: `.env` key parity with `.env.example`, and the `openpyxl` / `mysql-connector-python` imports required by `database/*.md`. |
| [start_services.py](start_services.py) | `python scripts/start_services.py` | Shared service checker/supervisor; use the project environment's Python. Reports `[✅]` successes, `[❌ ]` failures, `[❗️❗️]` limitations and `[ ℹ️  ]` local MySQL information, waits for readiness and stops its API/frontend on Ctrl+C. |
| [rebuild_clean_cases.sh](rebuild_clean_cases.sh) / [rebuild_clean_cases.ps1](rebuild_clean_cases.ps1) | `scripts/rebuild_clean_cases.sh` · `.\scripts\rebuild_clean_cases.ps1` | Rebuild `clean_cases` end to end: full loader rebuild (wipes enrichment — PR26 P1), then zone enrichment (client Q03/Q26), email-backed corporate accounts (client Q16) and delivery-backed driver attribution (client Q18), finishing with the [data health check](../database/check_clean_data.py). Connection settings from `.env` or explicit flags; documented in [database/case_log_loader.md](../database/case_log_loader.md). |
| [run_tests.sh](run_tests.sh) / [run_tests.ps1](run_tests.ps1) | `scripts/run_tests.sh` · `.\scripts\run_tests.ps1` | Verify the [development dependencies](../backend/api_service/requirements-dev.txt) (pytest, httpx, openpyxl, mysql-connector-python) import from the project venv, then run the Python test suite (`pytest backend database`). Extra arguments pass through to pytest. |
| [tests/test_start_services.py](tests/test_start_services.py) | `python -m unittest discover -s scripts/tests -v` | Checks startup failure handling, mandatory preflight, database probes, live-mode gating and owned-process cleanup. Requires the [development dependencies](../backend/api_service/requirements-dev.txt). |

Every startup checks these prerequisites before starting services; failures show a setup command or corrective action.

The Windows launcher sets UTF-8 output and enables Python UTF-8 mode, including
for inherited Python subprocesses. Emoji display still depends on the terminal
and font; Windows Terminal with an emoji-capable font is recommended.

| Check | When it fails |
|---|---|
| Launcher-level (both launchers): `.env` key parity with `.env.example`; `openpyxl` and `mysql-connector-python` imports | Copy/fill `.env`; install the packages per `database/case_log_loader.md` (`pip install openpyxl mysql-connector-python`). |
| Virtual environment, FastAPI/Pydantic/Uvicorn imports, `pip check` | Install/repair packages using the project Python and `backend/api_service/requirements.txt`. |
| Existing MySQL on `127.0.0.1:3306` | Reuse a responding MySQL server without Docker or MySQL client tools; schema/authentication validation stays in the database setup guide. |
| Docker CLI, Docker Desktop/daemon and Compose v2 | Required only when no existing MySQL is detected, or Docker mode is selected. Start Docker Desktop and enable WSL integration when needed. |
| Node on PATH and Vite-compatible version | Load the Node version manager or select a supported Node version in this terminal. |
| Frontend Vite dependencies | Run `npm --prefix frontend ci`; use `npm.cmd` in PowerShell. |
| API/frontend ports | Stop the known conflicting service or choose the launcher port options. |

All launchers accept the same options:

| Option | Purpose |
|---|---|
| `--mysql-mode auto` | Default: use existing MySQL on port 3306; otherwise start Docker MySQL. |
| `--mysql-mode local` | Require an already-running local MySQL; never use Docker. |
| `--mysql-mode docker` | Explicitly use Docker Compose MySQL. |
| `--skip-mysql` | Leave database management to the operator. |
| `--no-frontend` | Check/start the API and optional MySQL only. |
| `--api-port 8001` | Change API port; default `8000`. |
| `--frontend-port 5174` | Change frontend port; default `5173`. |
| `--reload` | Enable API development reload. |
| `--frontend-mode demo` | Default: synthetic frontend data. |
| `--frontend-mode live` | Use real API flows that are ready; triage requires sessions and a readable, seeded orders table. Weekly is enabled independently. Startup stops if no frontend flow is ready. Configure `CAPSTONE_DB_*` as described in the [provider](../backend/api_service/sql_provider.py); no synthetic fallback is used. |
| `--help` | Show all options. |

Keep the startup terminal open. Ctrl+C stops the launched API/frontend; Existing MySQL is never stopped; Docker MySQL and its volume also remain available. Logs are under ignored `output/startup/`; startup never installs packages, imports SQL, runs paid extraction or kills unrelated services.

For an existing local MySQL server, put its `CAPSTONE_DB_USER` and `CAPSTONE_DB_PASSWORD` in the project-root `.env`; the Compose defaults may not match your local login. Exported variables override `.env`. If live startup reports no ready flows, its `api.log` includes a credential-free database diagnosis (authentication, missing database/table, schema or access failure). Correct the configuration and rerun startup.

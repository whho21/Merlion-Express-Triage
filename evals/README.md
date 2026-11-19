# Evaluation runners

## Verify the project root

Make sure you are in `team2_merlion_express/` project-root directory.

**Linux, WSL, and macOS (Bash or zsh):**

```bash
if [ "$(basename "$PWD")" = "team2_merlion_express" ] &&
   [ -d backend ] && [ -d evals ] && [ -f docker-compose.yml ]; then
  printf 'Project root confirmed: %s\n' "$PWD"
else
  printf 'ERROR: change directory to team2_merlion_express/ first.\n' >&2
fi
```

**Windows (PowerShell):**

```powershell
$projectRoot = (Split-Path -Leaf (Get-Location).Path) -eq "team2_merlion_express"
$projectRoot = $projectRoot -and (Test-Path backend -PathType Container) -and (Test-Path evals -PathType Container) -and (Test-Path docker-compose.yml -PathType Leaf)
if ($projectRoot) {
    Write-Output "Project root confirmed: $((Get-Location).Path)"
} else {
    Write-Error "Change directory to team2_merlion_express/ first."
}
```

---

## MySQL connection settings

The provider reads connection settings from the process environment; it does
not load them from `.env`. Defaults are host `127.0.0.1`, port `3306`, user
`root`, password `capstone`, and database `merlion_express`. Override the
settings to match your local MySQL account. Set overrides in the same terminal
where you run the preflight and eval; `.env` is not loaded by the provider.

**Linux, WSL, and macOS (Bash or zsh):**

```bash
export CAPSTONE_DB_HOST=127.0.0.1
export CAPSTONE_DB_PORT=3306
export CAPSTONE_DB_USER=root
export CAPSTONE_DB_NAME=merlion_express
export CAPSTONE_DB_PASSWORD=<your-mysql-password>
```

**Windows PowerShell:**

```powershell
$env:CAPSTONE_DB_HOST = "127.0.0.1"
$env:CAPSTONE_DB_PORT = "3306"
$env:CAPSTONE_DB_USER = "root"
$env:CAPSTONE_DB_NAME = "merlion_express"
$env:CAPSTONE_DB_PASSWORD = <your-mysql-password>
```

Keep the password private and do not commit it. The provider's supported
variables are `CAPSTONE_DB_HOST`, `CAPSTONE_DB_PORT`, `CAPSTONE_DB_USER`,
`CAPSTONE_DB_PASSWORD`, and `CAPSTONE_DB_NAME`. Run the preflight and runner
from the same terminal after setting them.

### SQL database service verfication

The SQL cases need a reachable, seeded MySQL database and the local evidence
assets referenced by the cases. Follow the [database setup guide](../database/createdb_seed_sql_data.md)
to prepare MySQL. Check the provider before running the SQL cases:

**Linux, WSL, and macOS**

```bash
python -m scripts.check_sql_provider
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m scripts.check_sql_provider
```

The runner reports cases without aborting when MySQL is unavailable: the
synthetic cases can pass while SQL cases are marked `SKIP`. A successful
`--with-sql` run should pass all 26 HTTP cases; skipped SQL cases are not a
successful SQL evaluation.

MySQL being up does not guarantee that the provider can authenticate: a wrong
user or password also makes the SQL cases skip. For example, MySQL can return
`1045 (28000): Access denied for user 'root'@'localhost'` even while its TCP
port is accepting connections; the runner summarizes that as MySQL unavailable.
If the preflight fails, check the host, port, account, password, selected
database, and that the source dump has been imported. The preflight prints the
non-password connection settings to help diagnose configuration.

---

## One-time creation of .venv and install python libraries

- only need to do this once.

### Linux, WSL, and macOS (Bash or zsh)

```bash
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -r backend/api_service/requirements-dev.txt
```

### Windows (PowerShell)

Use Python 3.11 or newer. Create the environment only if it does not exist.
Activation is optional; the commands below call its interpreter directly:

```powershell
if (-not (Test-Path .venv\Scripts\python.exe)) { py -3.13 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r backend\api_service\requirements-dev.txt
```

If Python 3.13 is unavailable, replace `py -3.13` with `py -3.11` or another
installed Python 3.11+ version.

---

## Complaint API evaluations

### Quick Smoke Test
Following small synthetic smoke evaluation makes no live database or model calls:

**Linux, WSL, and macOS**

```bash
python -m evals.complaint_api_starter
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m evals.complaint_api_starter
```

### Full runner

The [HTTP case runner](./complaint_api_http_runner.py) exercises complaint,
follow-up and recovery cases from
[complaint_api_http_cases.json](./complaint_api_http_cases.json). It runs
synthetic cases by default:

**Linux, WSL, and macOS**

```bash
python -m evals.complaint_api_http_runner
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m evals.complaint_api_http_runner
```

### Full runner including tests using real SQL

Add `--with-sql` to include the seven SQL-backed cases:

**Linux, WSL, and macOS**

```bash
python -m evals.complaint_api_http_runner --with-sql
```

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m evals.complaint_api_http_runner --with-sql
```

## Unstructured Data Ingestion Evals

| Runner | Command from the project root | What it covers |
| --- | --- | --- |
| Developer A’s evidence runner | `python -m backend.unstructured.evals` | 21 extraction and retrieval cases, including FAISS. Cases that need missing local artifacts report `PENDING`.|

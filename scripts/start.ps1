# Windows PowerShell / PowerShell 7. Checks prerequisites before starting services; arguments match start.sh.
$ErrorActionPreference = 'Stop'
$Utf8 = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $Utf8
$OutputEncoding = $Utf8
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$ErrorIcon = [char]0x274C
$ProjectDir = Split-Path -Parent $PSScriptRoot
$ProjectPython = Join-Path $ProjectDir '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $ProjectPython -PathType Leaf)) {
    Write-Host "[$ErrorIcon ] Project Python environment missing. Follow backend/api_service/backend_API_setup.md."
    exit 1
}

# Same .env consistency check as start.sh: every active key in .env.example must
# also exist as an active line in .env (a commented-out key in either does not
# count). Values may stay empty where allowed.
$Example = Join-Path $ProjectDir '.env.example'
$EnvFile = Join-Path $ProjectDir '.env'
if (-not (Test-Path -LiteralPath $Example -PathType Leaf)) {
    Write-Host "[$ErrorIcon ] .env.example is missing from the project root."
    exit 1
}
if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) {
    Write-Host "[$ErrorIcon ] .env is missing. Copy .env.example to .env and fill it in (never commit .env)."
    exit 1
}
$Problems = 0
foreach ($Line in (Get-Content -LiteralPath $Example)) {
    $Trimmed = $Line.Trim()
    if ($Trimmed.Length -eq 0 -or $Trimmed.StartsWith('#')) { continue }
    $Key = ($Trimmed -split '=', 2)[0].Trim()
    if ($Key -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') {
        Write-Host "[$ErrorIcon ] Unexpected key in .env.example: $Key"
        $Problems = 1
        continue
    }
    $Pattern = '^\s*' + [regex]::Escape($Key) + '='
    if (-not (Select-String -LiteralPath $EnvFile -Pattern $Pattern -Quiet)) {
        Write-Host "[$ErrorIcon ] .env is missing the active key: $Key (present in .env.example)"
        $Problems = 1
    }
}
if ($Problems -ne 0) {
    Write-Host '    Add the missing keys to .env (values may stay empty where allowed), then rerun.'
    exit 1
}

# [bound] database/*.md guides (case_log_loader.md) require these packages in the
# checkout's venv: openpyxl (workbook loaders) and mysql-connector-python (MySQL).
foreach ($Package in @('openpyxl', 'mysql.connector')) {
    & $ProjectPython -c "import $Package" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[$ErrorIcon ] Python package missing in .venv: $Package. Run: .venv\Scripts\python.exe -m pip install openpyxl mysql-connector-python"
        $Problems = 1
    }
}
if ($Problems -ne 0) { exit 1 }

# [honest] backend/unstructured/requirements.txt (faiss-cpu, numpy) is OPTIONAL:
# without them semantic search degrades to the keyword fallback - a valid state,
# so their absence warns instead of blocking startup.
foreach ($Package in @('faiss', 'numpy')) {
    & $ProjectPython -c "import $Package" 2>$null
    if ($LASTEXITCODE -ne 0) {
        $WarningIcon = ([string][char]0x2757 + [char]0xFE0F) * 2
        Write-Host "[$WarningIcon] $Package not installed - semantic retrieval disabled, search falls back to keyword ranking (optional: .venv\Scripts\python.exe -m pip install -r backend\unstructured\requirements.txt)"
    }
}

# Default to live SQL-backed data. An explicit --frontend-mode from the caller
# wins, because argparse keeps the last occurrence (e.g. --frontend-mode demo).
& $ProjectPython (Join-Path $PSScriptRoot 'start_services.py') '--frontend-mode' 'live' @args
exit $LASTEXITCODE

# Windows PowerShell twin of run_tests.sh: verify the development dependencies
# (backend/api_service/requirements-dev.txt: pytest, httpx and the runtime pins
# openpyxl + mysql-connector-python), then run the Python test suite.
# Arguments pass through to pytest, e.g.: .\scripts\run_tests.ps1 -q -k weekly
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    Write-Host '[ ] Project Python environment missing. Follow backend/api_service/backend_API_setup.md.'
    exit 1
}

foreach ($Package in @('pytest', 'httpx', 'openpyxl', 'mysql.connector')) {
    & $Python -c "import $Package" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ ] Python package missing in .venv: $Package. Run: .venv\Scripts\python.exe -m pip install -r backend/api_service/requirements-dev.txt"
        exit 1
    }
}

Set-Location -LiteralPath $Root
& $Python -m pytest backend database @args
exit $LASTEXITCODE

# Windows PowerShell twin of rebuild_clean_cases.sh: rebuild the cleaned case log
# end to end in the supported order, then verify with database/check_clean_data.py.
#
#   1. load_clean_cases.py        - full rebuild; wipes all enrichment on every run
#                                   (PR26 review P1), so the three enrichment steps
#                                   below must always follow it.
#   2. populate_clean_zones.py    - client Q03/Q26: address-town reporting zones.
#   3. populate_clean_corporate.py - client Q16: email-backed corporate accounts.
#   4. populate_clean_identity.py - client Q18: driver attribution from the latest
#                                   delivery, not the hand-typed case log.
#
# Connection settings: pass the same flags the Python scripts take, or set none and
# the script reads CAPSTONE_DB_* from .env (explicit arguments always win).
#
# Usage (from the repository root):
#   .\scripts\rebuild_clean_cases.ps1
#   .\scripts\rebuild_clean_cases.ps1 --host 127.0.0.1 --user root --password ... --database merlion_express
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    Write-Host '[ ] Project Python environment missing. Follow backend/api_service/backend_API_setup.md.'
    exit 1
}

if ($args.Count -eq 0) {
    $EnvFile = Join-Path $Root '.env'
    if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) {
        Write-Host '[ ] No arguments given and .env not found; pass --host/--user/--password/--database.'
        exit 2
    }
    $Config = @{}
    foreach ($Line in (Get-Content -LiteralPath $EnvFile)) {
        $Trimmed = $Line.Trim()
        if ($Trimmed.Length -eq 0 -or $Trimmed.StartsWith('#')) { continue }
        $Parts = $Trimmed -split '=', 2
        if ($Parts.Count -eq 2) { $Config[$Parts[0].Trim()] = $Parts[1] }
    }
    if ($Config.ContainsKey('CAPSTONE_DB_HOST')) { $DbHost = $Config['CAPSTONE_DB_HOST'] } else { $DbHost = '127.0.0.1' }
    if ($Config.ContainsKey('CAPSTONE_DB_PORT')) { $DbPort = $Config['CAPSTONE_DB_PORT'] } else { $DbPort = '3306' }
    if ($Config.ContainsKey('CAPSTONE_DB_USER')) { $DbUser = $Config['CAPSTONE_DB_USER'] } else { $DbUser = 'root' }
    if ($Config.ContainsKey('CAPSTONE_DB_PASSWORD')) { $DbPassword = $Config['CAPSTONE_DB_PASSWORD'] } else { $DbPassword = 'capstone' }
    if ($Config.ContainsKey('CAPSTONE_DB_NAME')) { $Database = $Config['CAPSTONE_DB_NAME'] } else { $Database = 'merlion_express' }
    $RebuildArgs = @('--host', $DbHost, '--port', $DbPort, '--user', $DbUser,
                     '--password', $DbPassword, '--database', $Database)
} else {
    $RebuildArgs = $args
}

Set-Location -LiteralPath $Root

Write-Host '== preflight: corporate email artifact =='
& $Python database/populate_clean_corporate.py --check @RebuildArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '== 1/4 load_clean_cases.py (full rebuild; clears enrichment) =='
& $Python database/load_clean_cases.py @RebuildArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '== 2/4 populate_clean_zones.py (client Q03/Q26 address-town zones) =='
& $Python database/populate_clean_zones.py @RebuildArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '== 3/4 populate_clean_corporate.py (client Q16 email-backed accounts) =='
& $Python database/populate_clean_corporate.py @RebuildArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '== 4/4 populate_clean_identity.py (client Q18 delivery-backed drivers) =='
& $Python database/populate_clean_identity.py @RebuildArgs
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '== verification (database/check_clean_data.py: counts, enrichment, weekly views) =='
& $Python database/check_clean_data.py @RebuildArgs
exit $LASTEXITCODE

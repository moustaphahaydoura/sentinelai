param([switch]$Setup, [ValidateRange(1,65535)][int]$Port = 8000)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($Setup) {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        $python312 = $null
        if (Get-Command py -ErrorAction SilentlyContinue) {
            try {
                $candidate = & py -3.12 -c 'import sys; print(sys.executable)' 2>$null
                if ($LASTEXITCODE -eq 0) { $python312 = $candidate }
            } catch { $python312 = $null }
        }
        if (-not $python312 -and (Get-Command python -ErrorAction SilentlyContinue)) {
            $candidate = & python -c 'import sys; print(sys.executable if sys.version_info[:2] == (3,12) else "")'
            if ($LASTEXITCODE -eq 0) { $python312 = $candidate }
        }
        if (-not $python312) { throw 'Install Python 3.12 (64-bit), then run .\launch.ps1 -Setup again.' }
        & $python312 -m venv .venv
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    & .venv\Scripts\python.exe -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3,12) else 1)'
    if ($LASTEXITCODE) { throw 'The existing .venv must use Python 3.12. Rename it and rerun -Setup.' }
    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Install Node.js 22.18 or newer, then rerun -Setup.' }
    .venv\Scripts\python.exe -m pip install -r requirements-runtime.txt
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    Push-Location -LiteralPath frontend
    try {
        npm.cmd ci
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
        npm.cmd run build
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    } finally { Pop-Location }
}
if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe') -or -not (Test-Path -LiteralPath 'frontend\dist\index.html')) {
    throw 'Run .\launch.ps1 -Setup once with Python 3.12 and Node.js installed.'
}
$env:MPLCONFIGDIR = Join-Path $PSScriptRoot '.mpl-cache'
# One worker owns the replay session. Keep loopback binding for the local demo.
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port $Port

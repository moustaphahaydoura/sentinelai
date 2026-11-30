param([switch]$Setup, [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($Setup) {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        python -m venv .venv
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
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
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port $Port

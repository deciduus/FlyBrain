$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot ".runtime\flygym\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $venvPython)) {
    throw "The local runtime is missing. Run scripts\setup_runtime.ps1 first."
}

$env:FLYGYM_ASSET_CACHE_DIR = Join-Path $projectRoot ".runtime\.cache\flygym_assets"
$env:MPLCONFIGDIR = Join-Path $projectRoot ".runtime\.cache\matplotlib"
$env:NUMBA_CACHE_DIR = Join-Path $projectRoot ".runtime\.cache\numba"
Set-Location -LiteralPath $projectRoot
& $venvPython app.py
if ($LASTEXITCODE -ne 0) {
    throw "The FlyBrain local server exited with code $LASTEXITCODE."
}

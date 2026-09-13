param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 8766
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$reportRoot = Join-Path $projectRoot "outputs\brain-probe"
$pythonPath = Join-Path $projectRoot ".runtime\flygym\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "The project Python runtime is missing. Run scripts\setup_runtime.ps1 first."
}
if (-not (Test-Path -LiteralPath (Join-Path $reportRoot "index.html"))) {
    throw "No brain report is available yet. Run the brain probe first."
}

Write-Host "Brain experiment report: http://127.0.0.1:$Port/"
Write-Host "This serves recorded experiment files. Stop with Ctrl+C."
& $pythonPath -m http.server $Port --bind 127.0.0.1 --directory $reportRoot
if ($LASTEXITCODE -ne 0) {
    throw "The brain report server exited with code $LASTEXITCODE."
}

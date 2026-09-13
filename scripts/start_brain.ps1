$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $projectRoot ".runtime/brain/venv/Scripts/python.exe"
$source = Join-Path $projectRoot ".runtime/brain/source"
$kernel = Join-Path $source "outputs/doom/libneural.dll"
$graph = Join-Path $source "outputs/doom/malecns_v1/graph.npz"

foreach ($path in @($python, $source, $kernel, $graph)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing neural runtime artifact: $path. Run scripts/brain_runtime_setup/setup.ps1 first."
    }
}

$env:PYTHONPATH = $source
$env:DOOM_KERNEL_PATH = $kernel
Push-Location $projectRoot
try {
    & $python brain_app.py
    if ($LASTEXITCODE -ne 0) { throw "Neural service exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}

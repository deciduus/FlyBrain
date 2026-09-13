$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$python = Join-Path $projectRoot ".runtime/brain/venv/Scripts/python.exe"
$source = Join-Path $projectRoot ".runtime/brain/source"
$kernel = Join-Path $source "outputs/doom/libneural.dll"
$graph = Join-Path $source "outputs/doom/malecns_v1/graph.npz"
$manifest = Join-Path $projectRoot "outputs/brain-setup/setup-manifest.json"
$annotations = Join-Path $projectRoot ".runtime/brain/data/annotations.feather"

foreach ($path in @($python, $kernel, $graph, $manifest, $annotations)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing brain runtime artifact: $path" }
}

$env:PYTHONPATH = $source
$env:DOOM_KERNEL_PATH = $kernel
& $python (Join-Path $projectRoot "scripts/brain_probe.py") `
    --source-root $source `
    --graph-path $graph `
    --manifest-path $manifest `
    --annotations-path $annotations
if ($LASTEXITCODE -ne 0) {
    throw "MaleCNS probe failed with exit code $LASTEXITCODE"
}

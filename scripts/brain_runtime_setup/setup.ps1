param(
    [string]$BootstrapPython = ".runtime/flygym/Scripts/python.exe",
    [switch]$Rebuild
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$bootstrap = if ([IO.Path]::IsPathRooted($BootstrapPython)) {
    $BootstrapPython
} else {
    Join-Path $projectRoot $BootstrapPython
}
if (-not (Test-Path -LiteralPath $bootstrap)) {
    throw "Bootstrap Python was not found: $bootstrap"
}

$arguments = @((Join-Path $PSScriptRoot "setup_brain_runtime.py"), "--bootstrap-python", $bootstrap)
if ($Rebuild) { $arguments += "--rebuild" }
& $bootstrap @arguments
if ($LASTEXITCODE -ne 0) {
    throw "MaleCNS runtime setup failed with exit code $LASTEXITCODE"
}

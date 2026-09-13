param(
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot ".runtime\flygym\Scripts\python.exe"
$requirements = Join-Path $projectRoot "requirements-runtime.txt"

if (-not (Test-Path -LiteralPath $venvPython)) {
    if (-not $PythonExecutable) {
        $pathPython = Get-Command python -ErrorAction SilentlyContinue
        if ($pathPython) {
            $PythonExecutable = $pathPython.Source
        } else {
            $bundledPython = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
            if (Test-Path -LiteralPath $bundledPython) {
                $PythonExecutable = $bundledPython
            }
        }
    }
    if (-not $PythonExecutable -or -not (Test-Path -LiteralPath $PythonExecutable)) {
        throw "Python 3.12-3.14 was not found. Pass its full path with -PythonExecutable."
    }
    & $PythonExecutable -m venv (Join-Path $projectRoot ".runtime\flygym")
    if ($LASTEXITCODE -ne 0) {
        throw "Python could not create the project-local FlyGym environment."
    }
}

& $venvPython -m pip install -r $requirements
if ($LASTEXITCODE -ne 0) {
    throw "FlyGym runtime dependency installation failed."
}

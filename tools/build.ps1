# Build launcher: use only the project's environment or an explicit interpreter.
$ErrorActionPreference = 'Stop'
$sfRoot = Split-Path -Parent $PSScriptRoot
$sfPython = $env:SF_BUILD_PYTHON
if (-not $sfPython) { $sfPython = Join-Path $sfRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $sfPython -PathType Leaf)) {
    Write-Error 'Create a Python 3.12 x64 .venv and install requirements.txt, or set SF_BUILD_PYTHON. See docs/BUILD.md.'
    exit 1
}
# Wait explicitly: the launcher must not report success before Python exits.
& $sfPython -u (Join-Path $PSScriptRoot 'pipeline.py') @args | Out-Host
exit $LASTEXITCODE

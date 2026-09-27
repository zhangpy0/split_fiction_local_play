# Launcher only: locates Python 3.10+ and starts the interactive wizard.
# The process-scoped execution-policy option is passed by the .cmd file.
$ErrorActionPreference = 'Stop'
$sfRoot = Split-Path -Parent $PSScriptRoot
$sfCandidates = @(
    (Join-Path $sfRoot '.venv\Scripts\python.exe'),
    (Join-Path (Split-Path -Parent $sfRoot) 'itt-viewport-kbm-experiment\.venv\Scripts\python.exe')
)
foreach ($sfName in @('python.exe', 'python3.exe')) {
    $sfCommand = Get-Command $sfName -ErrorAction SilentlyContinue
    if ($sfCommand) { $sfCandidates += $sfCommand.Source }
}
$sfPython = $null
$sfPythonArgs = @()
foreach ($sfCandidate in ($sfCandidates | Select-Object -Unique)) {
    if (-not (Test-Path -LiteralPath $sfCandidate -PathType Leaf)) { continue }
    # Ignore Microsoft Store aliases; invoking them can open the Store.
    if ($sfCandidate -match '\\Microsoft\\WindowsApps\\') { continue }
    try {
        & $sfCandidate -I -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>$null
        if ($LASTEXITCODE -eq 0) { $sfPython = $sfCandidate; break }
    } catch { continue }
}
if (-not $sfPython) {
    $sfPyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($sfPyLauncher) {
        try {
            & $sfPyLauncher.Source -3 -I -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) {
                $sfPython = $sfPyLauncher.Source
                $sfPythonArgs = @('-3')
            }
        } catch {}
    }
}
if (-not $sfPython) {
    Write-Host 'No Python 3.10+ found. Install Python or create .venv in this project.'
    exit 1
}
$sfOldUtf8 = $env:PYTHONUTF8
$sfOldEncoding = $env:PYTHONIOENCODING
$sfExitCode = 1
Push-Location -LiteralPath $sfRoot
try {
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    & $sfPython @sfPythonArgs -u (Join-Path $PSScriptRoot 'live_test_wizard.py') @args
    $sfExitCode = $LASTEXITCODE
} finally {
    $env:PYTHONUTF8 = $sfOldUtf8
    $env:PYTHONIOENCODING = $sfOldEncoding
    Pop-Location
}
exit $sfExitCode

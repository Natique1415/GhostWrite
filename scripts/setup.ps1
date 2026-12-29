# Run from any location. Keep the developer environment inside this checkout.
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $python = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        py -3.13 -m venv .venv
        if ($LASTEXITCODE) { throw 'Creating the Python 3.13 environment failed.' }
    }

    & $python -c "import sys, platform; sys.exit(0 if sys.version_info[:2] == (3,13) and platform.machine() == 'AMD64' and sys.maxsize > 2**32 else 1)"
    if ($LASTEXITCODE) { throw 'The pinned dependencies require Python 3.13 x64.' }
    & $python -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE) { throw 'Installing locked dependencies failed.' }
    & $python -m pip install --no-index --no-build-isolation --no-deps -e .
    if ($LASTEXITCODE) { throw 'Installing GhostWrite failed.' }
    & $python -m pip check
    if ($LASTEXITCODE) { throw 'Dependency check failed.' }
} finally {
    Pop-Location
}

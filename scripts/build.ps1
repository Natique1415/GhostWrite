# Run setup.ps1 once before building.
$ErrorActionPreference = 'Stop'
$originalPath = $env:Path
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $python = '.\.venv\Scripts\python.exe'
    & $python -m pip install --disable-pip-version-check -r requirements-build.txt
    if ($LASTEXITCODE) { throw 'Installing packaging tools failed.' }
    # Exclude unrelated installations from native dependency discovery.
    $env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
    & $python -m PyInstaller --noconfirm --log-level WARN --workpath build/windows build.spec
    if ($LASTEXITCODE) { throw 'Packaging GhostWrite failed.' }
    $hash = (Get-FileHash -LiteralPath dist/GhostWrite.exe -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  GhostWrite.exe" | Set-Content -LiteralPath dist/GhostWrite.exe.sha256 -Encoding ascii
    Get-Item -LiteralPath dist/GhostWrite.exe
} finally {
    $env:Path = $originalPath
    Pop-Location
}

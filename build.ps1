$ErrorActionPreference = 'Stop'
$previousModulePath = $env:PYTHONPATH
$previousCachePath = $env:PYINSTALLER_CONFIG_DIR
Push-Location -LiteralPath $PSScriptRoot
try {
    $buildDependencies = Join-Path $PSScriptRoot '.build-deps'
    $env:PYTHONPATH = $buildDependencies
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build\cache'

    python -m pip install --no-cache-dir --target $buildDependencies -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the packaging dependencies.' }

    python -m PyInstaller --clean --noconfirm --onefile --windowed --name FileRenamer --specpath build app.py
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller could not build FileRenamer.exe.' }
    Write-Host 'Built dist\FileRenamer.exe'
}
finally {
    $env:PYTHONPATH = $previousModulePath
    $env:PYINSTALLER_CONFIG_DIR = $previousCachePath
    Pop-Location
}

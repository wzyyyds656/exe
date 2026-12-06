param(
    [string]$DistPath = (Join-Path $PSScriptRoot 'dist')
)

$ErrorActionPreference = 'Stop'
$previousModulePath = $env:PYTHONPATH
$previousCachePath = $env:PYINSTALLER_CONFIG_DIR
Push-Location -LiteralPath $PSScriptRoot
try {
    $buildDependencies = Join-Path $PSScriptRoot '.build-deps'
    $env:PYTHONPATH = $buildDependencies
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build\cache'

    python -m pip install --no-cache-dir -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install runtime dependencies.' }

    python -m pip install --no-cache-dir --target $buildDependencies -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the packaging dependencies.' }

    $excludeModules = @(
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineWidgets',
        'PySide6.QtWebEngineQuick',
        'PySide6.QtQuick',
        'PySide6.QtQml',
        'PySide6.Qt3DCore',
        'PySide6.Qt3DRender',
        'PySide6.QtMultimedia',
        'PySide6.QtMultimediaWidgets',
        'PySide6.QtPdf',
        'PySide6.QtPdfWidgets',
        'PySide6.QtCharts',
        'PySide6.QtSql',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'PySide6.QtBluetooth',
        'PySide6.QtPositioning',
        'PySide6.QtLocation',
        'PySide6.QtSensors',
        'PySide6.QtSerialPort',
        'PySide6.QtTest',
        'PySide6.QtDesigner',
        'PySide6.QtHelp',
        'PySide6.QtSvg',
        'PySide6.QtSvgWidgets',
        'tkinter'
    )
    $excludeArgs = foreach ($mod in $excludeModules) { '--exclude-module', $mod }
    $appIcon = Join-Path $PSScriptRoot 'app.ico'

    python -m PyInstaller --clean --noconfirm --onefile --windowed --name FileRenamer --specpath build --distpath $DistPath --icon $appIcon --add-data "$appIcon;." @excludeArgs app.py
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller could not build FileRenamer.exe.' }
    Write-Host "Built $(Join-Path $DistPath 'FileRenamer.exe')"
}
finally {
    $env:PYTHONPATH = $previousModulePath
    $env:PYINSTALLER_CONFIG_DIR = $previousCachePath
    Pop-Location
}

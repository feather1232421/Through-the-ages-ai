param([string]$PythonPath)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Push-Location -LiteralPath $root
$previousPath = $env:Path
try {
    . (Join-Path $PSScriptRoot "project_paths.ps1")
    if (-not $PythonPath -and $projectPaths.build_python_path) {
        $PythonPath = Resolve-ProjectPath $projectPaths.build_python_path
    }
    if (-not $PythonPath) { $PythonPath = "python" }
    $python = (Get-Command $PythonPath -ErrorAction Stop).Source
    $base = & $python -c "import sys; print(sys.base_prefix)"
    $condaDlls = Join-Path $base "Library/bin"
    if (Test-Path -LiteralPath $condaDlls) {
        $env:Path = "$condaDlls;$previousPath"
    }
    $out = Join-Path $root "runs/build/windows-host"
    if ($projectPaths.host_build_root) { $out = Resolve-ProjectPath $projectPaths.host_build_root }
    $stage = Join-Path $out ([guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $stage -Force | Out-Null
    Push-Location -LiteralPath web
    try {
        & npm.cmd run build
        if ($LASTEXITCODE) { throw "Frontend build failed" }
    } finally { Pop-Location }
    & $python -m PyInstaller --onefile --name ThroughTheAgesHost --paths src --paths scripts `
        --exclude-module torch --exclude-module numpy --exclude-module scipy --exclude-module matplotlib `
        --exclude-module IPython --exclude-module pytest --exclude-module tta.ai `
        --hidden-import tta.server.app --add-data "$(Join-Path $root 'src/tta/cards/symbols.json');tta/cards" `
        --add-data "$(Join-Path $root 'web/dist');web/dist" --distpath $stage --specpath $stage `
        --workpath (Join-Path $stage "build") scripts/lan_host.py
    if ($LASTEXITCODE) { throw "Host build failed" }
    $exe = Join-Path $stage "ThroughTheAgesHost.exe"
    $zip = Join-Path $stage "ThroughTheAgesHost-Windows-x64.zip"
    Compress-Archive -LiteralPath $exe, (Join-Path $root "LICENSE"), (Join-Path $root "docs/hosting.md") -DestinationPath $zip
    Write-Host "Release candidate: $zip"
    Get-FileHash -Algorithm SHA256 -LiteralPath $zip
} finally {
    $env:Path = $previousPath
    Pop-Location
}

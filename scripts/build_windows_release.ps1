param(
    [string]$PythonPath,
    [string]$Config,
    [string]$OutputRoot
)
$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "project_paths.ps1")
if (-not $PythonPath) { $PythonPath = $projectPaths.build_python_path }
if (-not $PythonPath) { $PythonPath = "python" }
if (-not $OutputRoot) { $OutputRoot = $projectPaths.host_build_root }
if (-not $OutputRoot) { $OutputRoot = "runs/build/windows-host" }

Push-Location $repoRoot
$previousPythonPath = $env:PYTHONPATH
try {
    $python = (Get-Command $PythonPath -ErrorAction Stop).Source
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    & $python -c "import torch, PyInstaller; assert torch.version.cuda is None, 'Install the CPU wheel of torch to build the Windows host'"
    if ($LASTEXITCODE) { throw "This build needs CPU PyTorch and PyInstaller." }
    $stage = Join-Path (Resolve-ProjectPath $OutputRoot) ([guid]::NewGuid().ToString("N"))
    $assets = Join-Path $stage "assets"
    New-Item -ItemType Directory -Path $assets -Force | Out-Null
    Push-Location web
    try {
        & npm.cmd run build
        if ($LASTEXITCODE) { throw "Web build failed" }
    } finally { Pop-Location }

    $dist = Join-Path $stage "dist"
    & $python -m PyInstaller --clean --onedir --name ThroughTheAgesHost --paths src --collect-all tta `
        --hidden-import tta.server.app --add-data "$(Join-Path $repoRoot 'web/dist');web/dist" `
        --distpath $dist --workpath (Join-Path $stage "build") --specpath $stage scripts/release_launcher.py
    if ($LASTEXITCODE) { throw "Host build failed" }

    $bundle = Join-Path $dist "ThroughTheAgesHost"
    $models = Join-Path $bundle "models"
    New-Item -ItemType Directory -Path $models | Out-Null
    Copy-Item -LiteralPath "LICENSE", "MODEL_LICENSE", "MODEL_NOTICE.md", "docs/hosting.md" -Destination $bundle
    if ($Config) {
        $export = Join-Path $stage "weights"
        & $python -m scripts.build_release_models --config $Config --output $export
        if ($LASTEXITCODE) { throw "Model export failed" }
        Copy-Item -Path (Join-Path $export "*.pt") -Destination $assets
        Copy-Item -Path (Join-Path $export "*.md"), (Join-Path $export "manifest.json") -Destination $models
    }

    $archive = Join-Path $assets "ThroughTheAgesHost-Windows-x64"
    & $python -c "import shutil, sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2])" $archive $bundle
    if ($LASTEXITCODE) { throw "ZIP creation failed" }
    Write-Host "Release assets: $assets"
    Get-ChildItem -LiteralPath $assets -File | Get-FileHash -Algorithm SHA256
} finally {
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}

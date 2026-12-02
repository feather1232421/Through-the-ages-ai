param(
    [string]$PythonPath,
    [string]$Config,
    [string]$OutputRoot = "runs/build/release-build"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "project_paths.ps1")
if (-not $PythonPath -and $projectPaths.build_python_path) {
    $PythonPath = Resolve-ProjectPath $projectPaths.build_python_path
}
if (-not $PythonPath) { $PythonPath = "python" }
if (-not $Config) {
    $Config = if ($projectPaths.models) { $projectPathsFile } else { "configs/release-models.json" }
}
$output = Join-Path $repoRoot $OutputRoot
$modelOutput = Join-Path $output "models"
$clientOutput = Join-Path $output "client"
if (Test-Path -LiteralPath (Join-Path $clientOutput "ThroughTheAgesAI/data")) {
    throw "This client has saved accounts. Choose a fresh -OutputRoot for the release build."
}

Push-Location $repoRoot
try {
    $previousPythonPath = $env:PYTHONPATH
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    Push-Location (Join-Path $repoRoot "web")
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Web build failed" }
    } finally { Pop-Location }

    & $PythonPath -m scripts.build_release_models --config $Config --output $modelOutput
    if ($LASTEXITCODE -ne 0) { throw "Model export failed" }

    & $PythonPath -m PyInstaller --noconfirm --clean --onedir `
        --name ThroughTheAgesAI --paths src --collect-all tta `
        --hidden-import tta.server.app --add-data "$(Join-Path $repoRoot 'web/dist');web/dist" `
        --distpath $clientOutput --workpath (Join-Path $output "pyinstaller-build") `
        --specpath $output scripts/release_launcher.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

    $bundle = Join-Path $clientOutput "ThroughTheAgesAI"
    $bundleModels = Join-Path $bundle "models"
    New-Item -ItemType Directory -Path $bundleModels -Force | Out-Null
    Copy-Item -Path (Join-Path $modelOutput "*") -Destination $bundleModels -Recurse -Force
    Copy-Item -LiteralPath "LICENSE", "MODEL_LICENSE", "MODEL_NOTICE.md" -Destination $bundle
    Write-Host "Release client: $bundle"
    Write-Host "Smoke test: & '$bundle\ThroughTheAgesAI.exe' --list-models"
    Write-Host "Package only the executable, _internal, release models and notices. Keep runtime data/ private."
} finally {
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}

param(
    [string]$Dataset,
    [ValidateRange(1, 65535)][int]$Port = 8765,
    [string]$PythonPath
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "project_paths.ps1")
if (-not $Dataset) { $Dataset = $projectPaths.review_dataset }
if (-not $Dataset) { $Dataset = "runs/data/datasets/human-vs-model-87559-review-2026-11-09" }
if (-not $PythonPath) {
    $PythonPath = if ($env:TTA_PYTHON) {
        $env:TTA_PYTHON
    } elseif ($projectPaths.python_path) {
        Resolve-ProjectPath $projectPaths.python_path
    } else {
        Join-Path $repoRoot ".venv\Scripts\python.exe"
    }
}
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw "Python executable was not found: $PythonPath; pass -PythonPath explicitly."
}
$pythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
$datasetPath = if ([System.IO.Path]::IsPathRooted($Dataset)) {
    $Dataset
} else {
    Join-Path $repoRoot $Dataset
}
if (-not (Test-Path -LiteralPath (Join-Path $datasetPath "positions.jsonl") -PathType Leaf)) {
    throw "Curation dataset was not found: $datasetPath"
}
$webRoot = Join-Path $repoRoot "web"
if (-not (Test-Path -LiteralPath (Join-Path $webRoot "dist\index.html") -PathType Leaf)) {
    if (-not (Test-Path -LiteralPath (Join-Path $webRoot "node_modules") -PathType Container)) {
        throw "web/node_modules is missing; run npm install in web first."
    }
    Push-Location $webRoot
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw "Web build failed." }
    } finally {
        Pop-Location
    }
}
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
try {
    $listener.Start()
} catch [System.Net.Sockets.SocketException] {
    throw "Port $Port is already in use; pass -Port with another port."
} finally {
    $listener.Stop()
}

Push-Location $repoRoot
$originalPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = Join-Path $repoRoot "src"
    & $pythonPath -c "import torch, fastapi, uvicorn"
    if ($LASTEXITCODE -ne 0) {
        throw "Python needs torch, FastAPI and Uvicorn; pass -PythonPath for the training environment."
    }
    Write-Host "Curation UI: http://127.0.0.1:$Port/curate" -ForegroundColor Green
    Write-Host "Dataset: $datasetPath" -ForegroundColor DarkYellow
    Write-Host "Keep this window open; press Ctrl+C to stop." -ForegroundColor DarkGray
    & $pythonPath -m scripts.curate_lite web --dataset $datasetPath --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Curation server exited with code $LASTEXITCODE." }
} finally {
    $env:PYTHONPATH = $originalPythonPath
    Pop-Location
}

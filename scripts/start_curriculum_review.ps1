param(
    [ValidateRange(1, 65535)][int]$Port = 8766,
    [string]$PythonPath = $env:TTA_PYTHON
)

. (Join-Path $PSScriptRoot "project_paths.ps1")
if (-not $PythonPath -and $projectPaths.python_path) {
    $PythonPath = Resolve-ProjectPath $projectPaths.python_path
}
if (-not $PythonPath) {
    $conda = Get-Command conda -ErrorAction SilentlyContinue
    if ($conda) {
        $envList = conda env list --json | ConvertFrom-Json
        $pytorch = $envList.envs | Where-Object { (Split-Path $_ -Leaf) -eq 'pytorch' } | Select-Object -First 1
        if ($pytorch) { $PythonPath = Join-Path $pytorch 'python.exe' }
    }
}

$dataset = $projectPaths.curriculum_dataset
if (-not $dataset) { $dataset = 'runs/analysis/keep/curriculum-v1/scripted-review-32' }
& (Join-Path $PSScriptRoot 'start_curation.ps1') -Port $Port -PythonPath $PythonPath -Dataset $dataset

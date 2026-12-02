# Read machine-specific settings only when a private copy exists.
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$projectPathsFile = Join-Path $projectRoot "configs/paths.json"
$projectPaths = if (Test-Path -LiteralPath $projectPathsFile -PathType Leaf) {
    Get-Content -LiteralPath $projectPathsFile -Raw -Encoding UTF8 | ConvertFrom-Json
}

function Resolve-ProjectPath([string]$Value) {
    if ([IO.Path]::IsPathRooted($Value)) { return $Value }
    return Join-Path $projectRoot $Value
}

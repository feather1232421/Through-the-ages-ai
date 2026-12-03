param([string]$PythonPath, [string]$Config, [string]$OutputRoot)

# Both build commands produce the lobby host with support for optional local weights.
& (Join-Path $PSScriptRoot "build_windows_release.ps1") @PSBoundParameters

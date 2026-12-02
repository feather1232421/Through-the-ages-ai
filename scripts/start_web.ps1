param(
    [ValidateRange(1, 65535)][int]$ApiPort = 8000,
    [ValidateRange(1, 65535)][int]$WebPort = 5173,
    [string]$PythonPath
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
. (Join-Path $PSScriptRoot "project_paths.ps1")
if (-not $PythonPath) { $PythonPath = $projectPaths.python_path }
if (-not $PythonPath) {
    $localConfigPath = Join-Path $repoRoot "configs\web-local.json"
    if (Test-Path -LiteralPath $localConfigPath -PathType Leaf) {
        $localConfig = Get-Content -LiteralPath $localConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $PythonPath = $localConfig.python_path
    }
    if (-not $PythonPath) {
        $PythonPath = ".venv\Scripts\python.exe"
    }
}
if (-not [System.IO.Path]::IsPathRooted($PythonPath)) {
    $PythonPath = Join-Path $repoRoot $PythonPath
}
$webRoot = Join-Path $repoRoot "web"
$nodeModules = Join-Path $webRoot "node_modules"
$vitePath = Join-Path $webRoot "node_modules\.bin\vite.cmd"
$apiLauncherPath = Join-Path $PSScriptRoot "run_web_api.py"

function Assert-LocalPortAvailable {
    param([int]$Port, [string]$Label)
    $listener = [System.Net.Sockets.TcpListener]::new(
        [System.Net.IPAddress]::Loopback, $Port
    )
    try {
        $listener.Start()
    } catch [System.Net.Sockets.SocketException] {
        throw "$Label port $Port is already in use. Close the old server or choose another port."
    } finally {
        $listener.Stop()
    }
}

if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
    throw "Python executable was not found: $PythonPath"
}
$pythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
if (-not (Test-Path -LiteralPath $nodeModules)) {
    throw "web/node_modules was not found. Run npm install in the web directory first."
}
if ($ApiPort -eq $WebPort) {
    throw "API and web ports must be different."
}
Assert-LocalPortAvailable -Port $ApiPort -Label "FastAPI"
Assert-LocalPortAvailable -Port $WebPort -Label "Web UI"

$startInfo = New-Object System.Diagnostics.ProcessStartInfo
$startInfo.FileName = $pythonPath
$startInfo.Arguments = ('"{0}" --host 127.0.0.1 --port {1} --parent-pid {2}' -f $apiLauncherPath, $ApiPort, $PID)
$startInfo.WorkingDirectory = $repoRoot
$startInfo.UseShellExecute = $false
$startInfo.CreateNoWindow = $true
$startInfo.RedirectStandardInput = $true
$apiProcess = New-Object System.Diagnostics.Process
$apiProcess.StartInfo = $startInfo
if (-not $apiProcess.Start()) {
    throw "FastAPI process could not be started."
}

try {
    Start-Sleep -Milliseconds 900
    if ($apiProcess.HasExited) {
        throw "FastAPI failed to start with exit code $($apiProcess.ExitCode)."
    }

    Write-Host "FastAPI: http://127.0.0.1:$ApiPort" -ForegroundColor DarkYellow
    Write-Host "Web UI:  http://127.0.0.1:$WebPort" -ForegroundColor Green
    Write-Host "Press Ctrl+C to stop both servers." -ForegroundColor DarkGray
    Push-Location $webRoot
    try {
        $env:TTA_API_PORT = $ApiPort
        & $vitePath --host 127.0.0.1 --port $WebPort --strictPort
    } finally {
        Remove-Item Env:TTA_API_PORT -ErrorAction SilentlyContinue
        Pop-Location
    }
} finally {
    if (-not $apiProcess.HasExited) {
        # Closing this pipe stops the real Python worker, even when virtualenv
        # launched it as a child of the redirector executable.
        $apiProcess.StandardInput.Close()
        if (-not $apiProcess.WaitForExit(3000)) {
            # Fallback for a worker that did not observe the pipe closure.
            try {
                & taskkill.exe /PID $apiProcess.Id /T /F 2>&1 | Out-Null
            } catch {
                Write-Warning "Could not stop the FastAPI process tree: $_"
            }
            if (-not $apiProcess.HasExited) {
                $apiProcess.Kill()
            }
            $apiProcess.WaitForExit()
        }
    }
    $apiProcess.Dispose()
}

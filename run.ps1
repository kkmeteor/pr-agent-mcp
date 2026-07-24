# PR-Agent MCP SSE Server startup script
# Run this script to start the MCP SSE server

$PythonExe = "C:\Users\tengfei.ma\pr_agent_env\Scripts\python.exe"
$ServerScript = Join-Path $PSScriptRoot "server.py"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Python executable not found: $PythonExe"
    exit 1
}

if (-not (Test-Path $ServerScript)) {
    Write-Error "server.py not found: $ServerScript"
    exit 1
}

Write-Host "Starting PR-Agent MCP SSE Server..." -ForegroundColor Cyan
Write-Host "Python:  $PythonExe"
Write-Host "Script:  $ServerScript"
Write-Host "SSE URL:     http://0.0.0.0:9000/sse"
Write-Host "Webhook URL: http://0.0.0.0:9000/webhook"
Write-Host ""

& $PythonExe $ServerScript

# PR-Agent MCP Server startup script
# Usage: .\run.ps1 [-Transport sse|streamable-http|both]
# Default: both (SSE + StreamableHTTP)

param(
    [ValidateSet("sse", "streamable-http", "both")]
    [string]$Transport = "both"
)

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

Write-Host "Starting PR-Agent MCP Server..." -ForegroundColor Cyan
Write-Host "Python:    $PythonExe"
Write-Host "Script:    $ServerScript"
Write-Host "Transport: $Transport"

if ($Transport -eq "sse" -or $Transport -eq "both") {
    Write-Host "SSE endpoint:            http://0.0.0.0:9000/sse"
}
if ($Transport -eq "streamable-http" -or $Transport -eq "both") {
    Write-Host "StreamableHTTP endpoint: http://0.0.0.0:9000/mcp"
}
Write-Host "Webhook endpoint:        http://0.0.0.0:9000/webhook"
Write-Host ""

& $PythonExe $ServerScript --transport $Transport

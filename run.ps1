# PR‑Agent MCP Server startup script
# Usage: .\run.ps1 [-Transport sse|streamable-http|both]
# Default: both (SSE + StreamableHTTP)

param(
    [ValidateSet("sse", "streamable-http", "both")]
    [string]$Transport = "both"
)

# 1. 先全部定义变量，再使用！
$env:PR_AGENT_EXE = "C:\Users\kkmet\env_pr_agent\Scripts\pr-agent.exe"
$PythonExe = "C:\Users\kkmet\AppData\Local\Programs\Python\Python312\python.exe"
$ServerScript = Join-Path $PSScriptRoot "server.py"

if (-not (Test-Path $ServerScript)) {
    Write-Error "server.py not found: $ServerScript"
    exit 1
}

Write-Host "Starting PR‑Agent MCP Server..." -ForegroundColor Cyan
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

# 最后才执行启动
& $PythonExe $ServerScript --transport $Transport

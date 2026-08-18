# Build and push PR-Agent MCP Server image to registry
# Usage: .\push.ps1 [-Registry 10.10.11.194:1000] [-Tag latest] [-NoBuild]

param(
    [string]$Registry = "10.10.11.194:1000",
    [string]$Tag = "latest",
    [switch]$NoBuild
)

$ImageName = "pr-agent-mcp"
$LocalImage = "pr-agent-mcp-65-pr-agent-mcp:$Tag"
$RemoteImage = "$Registry/${ImageName}:$Tag"

Write-Host "Registry:  $Registry" -ForegroundColor Cyan
Write-Host "Image:     $RemoteImage" -ForegroundColor Cyan
Write-Host ""

# Step 1: Build (unless -NoBuild)
if (-not $NoBuild) {
    Write-Host "==> Building image..." -ForegroundColor Yellow
    docker compose build
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Build failed"
        exit 1
    }
    Write-Host "==> Build complete" -ForegroundColor Green
} else {
    Write-Host "==> Skipping build (-NoBuild)" -ForegroundColor DarkGray
}

# Step 2: Tag
Write-Host "==> Tagging $LocalImage -> $RemoteImage" -ForegroundColor Yellow
docker tag "$LocalImage" "$RemoteImage"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Tag failed. Is the local image built? Run without -NoBuild first."
    exit 1
}

# Step 3: Push
Write-Host "==> Pushing to $RemoteImage ..." -ForegroundColor Yellow
docker push "$RemoteImage"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Push failed"
    exit 1
}

Write-Host ""
Write-Host "==> Done! Image pushed: $RemoteImage" -ForegroundColor Green

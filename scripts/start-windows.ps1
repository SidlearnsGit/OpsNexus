<#
.SYNOPSIS
  OpsNexus portable launcher for Windows (zero cloud hosting required).
.DESCRIPTION
  Runs OpsNexus locally on any Windows laptop/server:
  - Uses Docker Compose if Docker Desktop is running (optional -Monitoring for Prometheus/Grafana)
  - Otherwise sets up Python venv + Node dependencies automatically and runs FastAPI + Vite locally.
.PARAMETER Mode
  auto (default) | docker | local
.PARAMETER Monitoring
  Include Prometheus (:9090) and Grafana (:3000) when running in Docker mode.
.PARAMETER Stop
  Stop running local or Docker Compose OpsNexus processes cleanly.
#>
param(
  [ValidateSet("auto", "docker", "local")]
  [string]$Mode = "auto",
  [switch]$Monitoring,
  [switch]$Stop
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$PidDir = Join-Path $RepoRoot ".opsnexus-pids"
$BackendPidFile = Join-Path $PidDir "backend.pid"
$FrontendPidFile = Join-Path $PidDir "frontend.pid"

function Test-DockerReady {
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
  try {
    docker info *> $null
    return ($LASTEXITCODE -eq 0)
  } catch {
    return $false
  }
}

if ($Stop) {
  Write-Host "==> Stopping OpsNexus..." -ForegroundColor Cyan
  if (Test-Path $BackendPidFile) {
    $bpid = Get-Content $BackendPidFile
    Stop-Process -Id $bpid -Force -ErrorAction SilentlyContinue
    Remove-Item $BackendPidFile -Force -ErrorAction SilentlyContinue
    Write-Host "    Stopped local backend (PID $bpid)"
  }
  if (Test-Path $FrontendPidFile) {
    $fpid = Get-Content $FrontendPidFile
    Stop-Process -Id $fpid -Force -ErrorAction SilentlyContinue
    Remove-Item $FrontendPidFile -Force -ErrorAction SilentlyContinue
    Write-Host "    Stopped local frontend (PID $fpid)"
  }
  if (Test-DockerReady) {
    docker compose --profile monitoring down
    Write-Host "    Stopped Docker Compose services (volumes preserved)"
  }
  Write-Host "==> OpsNexus stopped cleanly." -ForegroundColor Green
  exit 0
}

$UseDocker = $false
if ($Mode -eq "docker") {
  if (-not (Test-DockerReady)) {
    throw "Docker mode requested, but Docker Desktop is not running or not installed."
  }
  $UseDocker = $true
} elseif ($Mode -eq "auto" -and (Test-DockerReady)) {
  $UseDocker = $true
}

if ($UseDocker) {
  Write-Host "==> Starting OpsNexus via Docker Compose..." -ForegroundColor Cyan
  if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "    Created .env from .env.example"
  }
  if ($Monitoring) {
    docker compose --profile monitoring up -d --wait
    Write-Host "    OpsNexus UI: http://127.0.0.1:8080" -ForegroundColor Green
    Write-Host "    Prometheus:  http://127.0.0.1:9090" -ForegroundColor Green
    Write-Host "    Grafana:     http://127.0.0.1:3000" -ForegroundColor Green
  } else {
    docker compose up -d --wait
    Write-Host "    OpsNexus UI: http://127.0.0.1:8080" -ForegroundColor Green
  }
  Write-Host "    API Docs:    http://127.0.0.1:8000/docs"
  Write-Host "    Stop with:   .\scripts\start-windows.ps1 -Stop"
  Start-Process "http://127.0.0.1:8080"
  exit 0
}

Write-Host "==> Starting OpsNexus in local mode (no Docker required)..." -ForegroundColor Cyan
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "Python 3.11+ is required when running without Docker. Install from https://www.python.org/downloads/"
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  throw "Node.js 20+ is required when running without Docker. Install from https://nodejs.org/"
}

$VenvPython = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$VenvUvicorn = Join-Path $RepoRoot "backend\.venv\Scripts\uvicorn.exe"
if (-not (Test-Path $VenvPython)) {
  Write-Host "    Creating Python virtual environment..."
  python -m venv (Join-Path $RepoRoot "backend\.venv")
  & $VenvPython -m pip install -r (Join-Path $RepoRoot "backend\requirements.txt")
}

$ViteBin = Join-Path $RepoRoot "frontend\node_modules\.bin\vite.cmd"
if (-not (Test-Path $ViteBin)) {
  Write-Host "    Installing frontend dependencies..."
  npm --prefix (Join-Path $RepoRoot "frontend") install
}

New-Item -ItemType Directory -Force -Path $PidDir | Out-Null

$BackendProc = Start-Process -FilePath $VenvUvicorn `
  -ArgumentList "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000" `
  -PassThru -WindowStyle Minimized
Set-Content -Path $BackendPidFile -Value $BackendProc.Id

$FrontendProc = Start-Process -FilePath $ViteBin `
  -ArgumentList "frontend", "--host", "127.0.0.1", "--port", "5173" `
  -PassThru -WindowStyle Minimized
Set-Content -Path $FrontendPidFile -Value $FrontendProc.Id

Start-Sleep -Seconds 3
Write-Host "==> OpsNexus is running locally!" -ForegroundColor Green
Write-Host "    OpsNexus UI: http://127.0.0.1:5173"
Write-Host "    API Docs:    http://127.0.0.1:8000/docs"
Write-Host "    Metrics:     http://127.0.0.1:8000/metrics"
Write-Host "    Stop with:   .\scripts\start-windows.ps1 -Stop"
Start-Process "http://127.0.0.1:5173"

# AgentForge local runner: starts backend (:8000) and frontend (:3000) together.
# Usage (from the agentforge/ directory):
#   powershell -ExecutionPolicy Bypass -File scripts/run_local.ps1
# Requires: Python 3.11+ with backend deps installed, Node 18+ with frontend deps installed.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

$env:PYTHONPATH = "$Root\backend"
$env:DATABASE_URL = "sqlite:///$($Root -replace '\\','/')/data/agentforge.db"
$env:REDIS_URL = "redis://localhost:6379/0"
$env:LLM_PROVIDER = if ($env:LLM_PROVIDER) { $env:LLM_PROVIDER } else { "mock" }
$env:WORKER_MODE = "thread"
if (-not $env:SECRET_KEY) { $env:SECRET_KEY = "dev-secret-change-me" }
$env:APP_ENV = "development"
$env:WORKSPACE_DIR = "$Root\workspace"
$env:RAG_DIR = "$Root\data\rag"

Write-Output "Starting AgentForge backend on http://127.0.0.1:8000 ..."
Start-Process -FilePath "python" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory "$Root\backend"

Write-Output "Starting AgentForge frontend on http://127.0.0.1:3000 ..."
Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run start" -WorkingDirectory "$Root\frontend"

Start-Sleep -Seconds 12
try {
    $b = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 10
    Write-Output "backend :8000 -> $($b.status)"
} catch { Write-Output "backend :8000 NOT READY YET (check data/server output above)" }
try {
    $f = Invoke-WebRequest -Uri "http://127.0.0.1:3000/login" -TimeoutSec 10 -UseBasicParsing
    Write-Output "frontend :3000 -> $($f.StatusCode)"
} catch { Write-Output "frontend :3000 NOT READY YET (first start takes ~30s)" }
Write-Output "Done. Demo login: demo@agentforge.dev / demo12345"

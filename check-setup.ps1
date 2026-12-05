# BrightInfoTech Laptop Setup & Health Verification Script
$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=== BrightInfoTech Exam Portal - Laptop Environment Check ===" -ForegroundColor Cyan

# 1. Node & pnpm
$nodeVer = node --version
Push-Location (Join-Path $root "frontend")
$pnpmVer = pnpm --version
Pop-Location
Write-Host ("Node.js:          " + ($(if ($nodeVer) { $nodeVer } else { "MISSING" })))
Write-Host ("pnpm:             " + ($(if ($pnpmVer) { $pnpmVer } else { "MISSING" })))

# 2. Backend venv
$pyExe = Join-Path $root "backend\.venv\Scripts\python.exe"
if (Test-Path $pyExe) {
    $pyVer = & $pyExe --version
    Write-Host ("Backend Python:   OK ($pyVer)") -ForegroundColor Green
} else {
    Write-Host "Backend Python:   MISSING backend\.venv (run: cd backend; python -m venv .venv)" -ForegroundColor Red
}

# 3. Frontend node_modules
if (Test-Path (Join-Path $root "frontend\node_modules")) {
    Write-Host "Frontend modules: OK" -ForegroundColor Green
} else {
    Write-Host "Frontend modules: MISSING (run: cd frontend; pnpm install)" -ForegroundColor Red
}

# 4. .env checks
$backendEnv = Join-Path $root "backend\.env"
$rootEnv = Join-Path $root ".env"
$envFile = if (Test-Path $backendEnv) { $backendEnv } elseif (Test-Path $rootEnv) { $rootEnv } else { $null }

if ($envFile) {
    Write-Host "Env file found:   $envFile" -ForegroundColor Green
    $lines = Get-Content $envFile
    $aiProvider = ($lines | Where-Object { $_ -match '^AI_PROVIDER=' } | Select-Object -First 1)
    Write-Host ("  $aiProvider")
    Write-Host "  AI API Key:     Managed securely in Admin Dashboard -> Settings UI (not .env)" -ForegroundColor Cyan
} else {
    Write-Host "Env file:         MISSING (run: copy .env.example backend\.env)" -ForegroundColor Yellow
}

Write-Host "`nRead FULL_LAPTOP_SETUP.md for step-by-step run & verification commands." -ForegroundColor Cyan

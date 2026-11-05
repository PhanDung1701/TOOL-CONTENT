# AutoScript Studio - single-window launcher (PowerShell 5.1 safe, ASCII only)
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Root) { $Root = (Get-Location).Path }
Set-Location -LiteralPath $Root
try { $Host.UI.RawUI.WindowTitle = "AutoScript Studio" } catch {}

function Write-Banner {
    Write-Host ""
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host "   AutoScript Studio PRO - 1 cua so (Backend + Frontend)" -ForegroundColor Cyan
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host ""
}

Write-Banner

# Prefer Windows Terminal (2 tabs = 1 window) when available
$wt = $null
$wtCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Microsoft\WindowsApps\wt.exe"),
    (Join-Path $env:ProgramFiles "Windows Terminal\wt.exe")
)
foreach ($cand in $wtCandidates) {
    if (Test-Path -LiteralPath $cand) {
        $wt = $cand
        break
    }
}
if (-not $wt) {
    $cmdWt = Get-Command wt.exe -ErrorAction SilentlyContinue
    if ($cmdWt) { $wt = $cmdWt.Source }
}

if ($wt -and $env:AUTOSCRIPT_FORCE_SINGLE_CMD -ne "1") {
    Write-Host "Mo Windows Terminal (2 tab trong 1 cua so)..." -ForegroundColor Green
    & (Join-Path $Root "stop.ps1") | Out-Null

    # String concat avoids nested quote escapes; & is cmd-safe
    $backendCmd = 'cd /d "' + $Root + '" & call run_backend.bat'
    $frontendCmd = 'cd /d "' + $Root + '" & call run_frontend.bat'

    $wtArgs = @(
        "-w", "0",
        "new-tab", "--title", "Backend :8001", "cmd", "/k", $backendCmd,
        ";",
        "new-tab", "--title", "Frontend :5173", "cmd", "/k", $frontendCmd
    )
    Start-Process -FilePath $wt -ArgumentList $wtArgs | Out-Null
    Start-Sleep -Seconds 3
    Start-Process "http://127.0.0.1:5173" | Out-Null
    Write-Host "Da mo 1 Windows Terminal voi 2 tab. Co the dong cua so nay." -ForegroundColor Green
    exit 0
}

# Fallback: both servers in THIS console
Write-Host "[0/3] Don server cu tren cong 8001 / 5173..." -ForegroundColor Yellow
& (Join-Path $Root "stop.ps1")

$python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    $python = "C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python\python.exe"
}

$venvScripts = Join-Path $Root ".venv\Scripts"
$nodeDir = "C:\Program Files\nodejs"
$wingetLinks = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"
$env:PYTHONPATH = $Root
$env:PATH = "$venvScripts;$nodeDir;$wingetLinks;$env:PATH"

$logDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$backendOut = Join-Path $logDir "backend.out.log"
$backendErr = Join-Path $logDir "backend.err.log"

Write-Host "[1/3] Backend http://127.0.0.1:8001  (log: logs\backend.*.log)" -ForegroundColor Green
$backend = Start-Process -FilePath $python `
    -ArgumentList @("-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8001") `
    -WorkingDirectory $Root `
    -RedirectStandardOutput $backendOut `
    -RedirectStandardError $backendErr `
    -PassThru `
    -WindowStyle Hidden

Write-Host "[2/3] Doi backend san sang..." -ForegroundColor Green
$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8001/api/health" -TimeoutSec 2
        if ($r.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 1
    }
}
if ($ready) {
    Write-Host "      Backend OK." -ForegroundColor Green
} else {
    Write-Host "      Backend chua san - frontend se tu thu lai." -ForegroundColor Yellow
}

Write-Host "[3/3] Frontend http://127.0.0.1:5173" -ForegroundColor Green
Write-Host ""
Write-Host "Giu cua so nay mo. Ctrl+C de tat Backend + Frontend." -ForegroundColor Cyan
Write-Host ("Projects: " + (Join-Path $Root "projects")) -ForegroundColor DarkGray
Write-Host ""

Start-Process "http://127.0.0.1:5173" | Out-Null

Push-Location (Join-Path $Root "frontend")
try {
    npm run dev -- --host 127.0.0.1 --port 5173
} finally {
    Pop-Location
    Write-Host ""
    Write-Host "Dang tat Backend..." -ForegroundColor Yellow
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
    & (Join-Path $Root "stop.ps1")
    Write-Host "Da dung AutoScript Studio." -ForegroundColor Green
}

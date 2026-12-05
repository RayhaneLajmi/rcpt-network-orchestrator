# Runs RCPT natively on this PC and exposes it through a free Cloudflare quick tunnel (https://<random>.trycloudflare.com).
# Every time a link is created it is shown in a banner, copied to the clipboard and written to RCPT_LINK.txt.
# If Cloudflare drops the tunnel, a new one is started automatically (with a new link).
# The link changes on every (re)start and there is no Cloudflare Access login in front - fine for testing.
# Usage: double-click Start_RCPT_Online.bat, or:  powershell -ExecutionPolicy Bypass -File Deploy_QuickTunnel.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Missing .venv. Run: python -m venv .venv; .venv\Scripts\pip install -e ." }

$cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cloudflared) { $cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cloudflared)) { throw "cloudflared not found. Install it: winget install Cloudflare.cloudflared" }

# Load KEY=VALUE lines from .env (trimmed, so CRLF line endings don't leak into values).
if (Test-Path .env) {
    Get-Content .env | Where-Object { $_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$' } | ForEach-Object {
        $v = $Matches[2].Trim()
        if ($v) { [Environment]::SetEnvironmentVariable($Matches[1], $v, "Process") }
    }
}
# Always use this folder's database, so the admin account and data survive restarts no matter where this is launched from.
if (-not $env:RCPT_DB_URL) { $env:RCPT_DB_URL = "sqlite:///" + ((Join-Path $PSScriptRoot "rcpt_app.db") -replace '\\', '/') }
if (-not $env:RCPT_SETUP_TOKEN) { throw "Set RCPT_SETUP_TOKEN in .env first (see deploy/cloudflare/.env.example)." }

$linkFile = Join-Path $PSScriptRoot "RCPT_LINK.txt"
$tunnelLog = Join-Path $env:TEMP "rcpt-tunnel.log"

function Test-Health {
    try { Invoke-WebRequest http://127.0.0.1:8470/api/health -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false }
}

function Show-Link([string]$url) {
    $line = "=" * 72
    Write-Host ""
    Write-Host $line -ForegroundColor Green
    Write-Host "  RCPT is online:  $url" -ForegroundColor Black -BackgroundColor Green
    Write-Host "  (copied to the clipboard and saved to RCPT_LINK.txt)" -ForegroundColor Green
    Write-Host $line -ForegroundColor Green
    Write-Host ""
    try { Set-Clipboard -Value $url } catch { }
    Set-Content -Path $linkFile -Value "$url`r`nCreated $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'). This link changes whenever the tunnel restarts." -Encoding utf8
    $host.UI.RawUI.WindowTitle = "RCPT online - $url"
}

# Bind to localhost only; cloudflared (also local, so trusted for X-Forwarded-*) is the only way in from outside.
$server = $null
if (Test-Health) {
    Write-Host "RCPT is already running on http://127.0.0.1:8470 - reusing it." -ForegroundColor Yellow
} else {
    $server = Start-Process $python -ArgumentList "-m", "rcpt.web.server", "--host", "127.0.0.1", "--port", "8470" -PassThru -NoNewWindow
    $ok = $false
    foreach ($i in 1..30) { if (Test-Health) { $ok = $true; break }; Start-Sleep 1 }
    if (-not $ok) { throw "RCPT did not start on port 8470." }
}
Write-Host "RCPT is up on http://127.0.0.1:8470. Starting the tunnel... (Ctrl+C or close this window to stop)" -ForegroundColor Green

$tunnel = $null
try {
    while ($true) {
        Remove-Item $tunnelLog, "$tunnelLog.out" -ErrorAction SilentlyContinue
        $tunnel = Start-Process $cloudflared -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8470" `
            -PassThru -WindowStyle Hidden -RedirectStandardError $tunnelLog -RedirectStandardOutput "$tunnelLog.out"
        $url = $null
        $lastCheck = Get-Date
        while (-not $tunnel.HasExited) {
            Start-Sleep 2
            $text = Get-Content $tunnelLog -Raw -ErrorAction SilentlyContinue
            if (-not $url -and $text -match 'https://[a-z0-9-]+\.trycloudflare\.com') {
                $url = $Matches[0]
                Show-Link $url
            }
            # Cloudflare forgot this quick tunnel (seen after network hiccups): cloudflared would retry forever, so restart it.
            if ($url -and $text -match 'Tunnel not found') {
                Write-Host "Cloudflare dropped the tunnel - creating a new one (the link will change)..." -ForegroundColor Yellow
                break
            }
            if (((Get-Date) - $lastCheck).TotalSeconds -ge 30) {
                $lastCheck = Get-Date
                if (-not (Test-Health)) { Write-Host "Warning: RCPT on port 8470 is not answering." -ForegroundColor Red }
            }
        }
        if (-not $tunnel.HasExited) { Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue }
        if (-not $url) { Write-Host "The tunnel did not start (check your internet connection). Retrying in 10s..." -ForegroundColor Red; Start-Sleep 8 }
        Start-Sleep 2
    }
} finally {
    if ($tunnel -and -not $tunnel.HasExited) { Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue }
    if ($server -and -not $server.HasExited) { Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue }
    if (Test-Path $linkFile) { Set-Content -Path $linkFile -Value "RCPT is offline (stopped $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))." -Encoding utf8 }
}

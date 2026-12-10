param(
    [ValidateSet('Simulator','RealWiFi','RealUSB')]
    [string]$Mode = 'Simulator'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Python venv not found. Run setup from README.md.' }
if (-not (Test-Path (Join-Path $root 'gateway\main.py'))) { throw 'gateway/main.py not found. Copy this script to the SmartRoom_BTL_Starter project root.' }

$existing = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($existing) { throw 'TCP port 8000 is already listening. Stop the old gateway before launching another demo.' }

$oldBridge = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^python(w)?\.exe$' -and $_.CommandLine -match 'gateway[/\\]coreiot_bridge\.py' }
if ($oldBridge) { throw 'An old CoreIOT bridge is running. Stop it before starting a second one.' }

$env:COREIOT_HOST = 'app.coreiot.io'
$env:COREIOT_PORT = '1883'
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 32
$rng.GetBytes($bytes)
$env:SMARTROOM_BRIDGE_KEY = [Convert]::ToBase64String($bytes)
$rng.Dispose()
$env:COREIOT_TOKEN = Read-Host 'CoreIOT Gateway token (hidden)' -AsSecureString | ForEach-Object { [System.Net.NetworkCredential]::new('', $_).Password }
if ([string]::IsNullOrWhiteSpace($env:COREIOT_TOKEN)) { throw 'No CoreIOT token supplied.' }

# Isolate the demonstration from historical commands and the user's original smartroom.db.
$sessionTag = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
$env:SMARTROOM_DB = Join-Path $root ('smartroom_demo_' + $Mode.ToLowerInvariant() + '_' + $sessionTag + '.db')
$listenHost = if ($Mode -eq 'RealWiFi') { '0.0.0.0' } else { '127.0.0.1' }

Write-Host "Demo mode: $Mode"
Write-Host "Local Gateway bind: $listenHost`:8000"
Write-Host "Demo database: $env:SMARTROOM_DB"
Write-Host 'Bridge key generated and shared via process environment (not clipboard).'
if ($Mode -eq 'RealWiFi') {
    Write-Warning 'Port 8000 is reachable on available interfaces if the firewall allows. Only use a trusted PRIVATE LAN.'
    Write-Host 'Check ipconfig for the CURRENT Wi-Fi IPv4 address; last known value was 10.95.146.42 (verify with ipconfig).'
}

Start-Process powershell.exe -WorkingDirectory $root -ArgumentList @(
    '-NoExit','-Command', "Write-Host '[1 GATEWAY]'; & '$python' -m uvicorn gateway.main:app --host $listenHost --port 8000"
)
Start-Sleep -Seconds 2

if ($Mode -eq 'Simulator') {
    Start-Process powershell.exe -WorkingDirectory $root -ArgumentList @(
        '-NoExit','-Command', "Write-Host '[2 SIMULATOR]'; & '$python' simulator/simulate_devices.py"
    )
}

Start-Process powershell.exe -WorkingDirectory $root -ArgumentList @(
    '-NoExit','-Command', "Write-Host '[3 COREIOT BRIDGE]'; & '$python' gateway/coreiot_bridge.py --watch --rpc --interval 5"
)

Write-Host 'Started. Open http://127.0.0.1:8000 and https://app.coreiot.io.'
if ($Mode -ne 'Simulator') {
    Write-Warning 'Real mode does NOT automatically connect ESP32 hardware. Start/flash your teammate firmware or serial adapter separately.'
}
Write-Host 'To stop: Ctrl+C in each spawned PowerShell window.'

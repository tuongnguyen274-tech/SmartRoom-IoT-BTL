param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# Deliberately narrow allowlist. Never delete an unknown file automatically.
$oldDocs = @(
  'CHANGELOG_T15_LIGHT_ONLY.md',
  'README_DEMO_REAL_HARDWARE.md',
  'README_N06_EVENT_DETECTION.md',
  'README_SMARTROOM_DEMO_START_TO_FINISH.md',
  'README_STATUS_LEVELS.md',
  'STEP2_COREIOT.md',
  'STEP4_README.md'
)

$docs = @($oldDocs | ForEach-Object { Get-Item -LiteralPath (Join-Path $root $_) -ErrorAction SilentlyContinue } | Where-Object { $null -ne $_ })
$demoDbs = @(Get-ChildItem -LiteralPath $root -File -Filter 'smartroom_demo_*.db' -ErrorAction SilentlyContinue)
$hardwareDb = @(Get-Item -LiteralPath (Join-Path $root 'smartroom_hardware_test.db') -ErrorAction SilentlyContinue)
$toDelete = @($docs) + @($demoDbs) + @($hardwareDb)
$toDelete = @($toDelete | Where-Object { $null -ne $_ })

Write-Host '=== Smart Room cleanup preview ==='
Write-Host ('Project: ' + $root)
Write-Host ('Items found: ' + $toDelete.Count)
$toDelete | ForEach-Object { Write-Host ('  ' + $_.Name + ' (' + $_.Length + ' bytes)') }
Write-Host 'PRESERVED: README.md, smartroom.db, smartroom_before_hardware.db, .env, .venv, .git, all source code.'

if (-not $Apply) {
  Write-Host 'PREVIEW ONLY. To delete these listed files: .\CLEANUP_SMARTROOM.ps1 -Apply'
  return
}

# Check active Gateway/bridge/simulator before deleting any database.
$gatewayPort = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)
$runningSmartroom = @(Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match '^python(w)?\.exe$' -and
    $_.CommandLine -match 'gateway[/\\]coreiot_bridge\.py|simulator[/\\]simulate_devices\.py|uvicorn\s+gateway\.main:app'
})
if ($gatewayPort.Count -gt 0 -or $runningSmartroom.Count -gt 0) {
  Write-Warning 'Port 8000 or a Smart Room process is active. Stop old Gateway/bridge/simulator first (Ctrl+C). No files deleted.'
  return
}

if ($toDelete.Count -eq 0) { Write-Host 'Nothing to remove.'; return }
foreach ($file in $toDelete) {
  Remove-Item -LiteralPath $file.FullName -Force -ErrorAction Stop
  Write-Host ('Removed: ' + $file.Name)
}
Write-Host 'Cleanup complete. Your main database and historical backup remain untouched.'

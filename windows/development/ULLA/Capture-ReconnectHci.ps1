<#
.SYNOPSIS
    Record a raw-HCI ETW trace (BthPort HCIRAW) for a fixed time, for the
    case-lid / walk-away reconnect tests. Requires elevation. Inbox provider only.
    The ETL holds device addresses: keep it local. Decode with hci_trace.py.
#>
param([int]$Seconds = 300)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$out = Join-Path $root "captures\pro3-aap\hci-reconnect-$stamp"
New-Item -ItemType Directory -Force $out | Out-Null
$etl = Join-Path $out 'trace.etl'
$session = 'ULLA-BTH-RECONNECT'
logman stop $session -ets 2>$null | Out-Null
logman start $session -p '{8A1F9517-3A8C-4A9E-A018-4F17A200F277}' 0xE000000000000000 0xff -o $etl -bs 1024 -nb 64 256 -ets | Out-Null
"started $((Get-Date).ToUniversalTime().ToString('HH:mm:ss')) UTC" | Set-Content (Join-Path $out 'run.txt')
Write-Host "HCI trace running for $Seconds s -> $etl" -ForegroundColor Yellow
Start-Sleep -Seconds $Seconds
logman stop $session -ets | Out-Null
"stopped $((Get-Date).ToUniversalTime().ToString('HH:mm:ss')) UTC" | Add-Content (Join-Path $out 'run.txt')
Write-Host 'Trace saved.' -ForegroundColor Green
Start-Sleep -Seconds 3

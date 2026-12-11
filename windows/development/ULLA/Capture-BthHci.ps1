<#
.SYNOPSIS
    Run the NTPods ULLA start probe under a raw-HCI ETW trace of the Windows
    Bluetooth port driver (inbox provider; no extra tools). Requires elevation.

    Runs: (1) start + stop, then (2) start without stop. Writes per-run ETL and
    probe JSON to captures\pro3-aap\hci-<stamp>\. ETL files contain raw HCI
    and therefore device addresses: keep them local, never publish them.
#>
param(
    [int]$ObserveSeconds = 50,
    [int]$GapSeconds = 20,
    [string]$Python = 'py'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$out = Join-Path $root "captures\pro3-aap\hci-$stamp"
New-Item -ItemType Directory -Force $out | Out-Null
$probe = Join-Path $root 'development\ULLA\ntpods_ulla_probe.py'
$bthport = '{8A1F9517-3A8C-4A9E-A018-4F17A200F277}'   # HCIRAW|HCI|L2CAP
$bthusb  = '{33693E1D-246A-471B-83BE-3E75F47A832D}'
$session = 'ULLA-BTH-HCI'

function Invoke-Run([string]$name, [string[]]$extra) {
    $etl = Join-Path $out "$name.etl"
    logman stop $session -ets 2>$null | Out-Null
    logman start $session -p $bthport 0xE000000000000000 0xff -o $etl -bs 1024 -nb 64 256 -ets | Out-Null
    logman update $session -p $bthusb 0xffffffffffffffff 0xff -ets | Out-Null
    Start-Sleep -Seconds 2
    $utc = (Get-Date).ToUniversalTime().ToString('HH:mm:ss.fff')
    Write-Host "`n=== $name : sending 0x36 at $utc UTC - note when ANC turns off ===" -ForegroundColor Yellow
    [console]::Beep(880, 300)
    & $Python -3.12 -B $probe --mode 0 --observe $ObserveSeconds @extra --out (Join-Path $out "$name.json") |
        Out-File (Join-Path $out "$name.stdout.txt")
    logman stop $session -ets | Out-Null
    Write-Host "=== $name done; trace saved ===" -ForegroundColor Green
    "$name sent_utc=$utc" | Add-Content (Join-Path $out 'runs.txt')
}

Invoke-Run 'run1-start-stop' @()
Write-Host "Waiting $GapSeconds s for the AirPods to reconnect..."
Start-Sleep -Seconds $GapSeconds
Invoke-Run 'run2-start-nostop' @('--no-stop')
Write-Host "`nAll done. Output: $out" -ForegroundColor Cyan
Start-Sleep -Seconds 5

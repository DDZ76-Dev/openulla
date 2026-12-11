# Force Windows to page a paired classic device: an uncached SDP query over WinRT.
# Usage: powershell.exe -NoProfile -File Invoke-BtPage.ps1 -NameLike '*AirPods Pro 3'
# Prints only timing and result; never the device address.
param([string]$NameLike = '*AirPods Pro 3', [switch]$StatusOnly)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } |
    Select-Object -First 1
function Await($op, [Type]$t, [int]$ms = 30000) {
    $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op))
    if (-not $task.Wait($ms)) { return $null }
    $task.Result
}
[Windows.Devices.Bluetooth.BluetoothDevice, Windows.Devices.Bluetooth, ContentType = WindowsRuntime] | Out-Null
[Windows.Devices.Bluetooth.Rfcomm.RfcommDeviceServicesResult, Windows.Devices.Bluetooth, ContentType = WindowsRuntime] | Out-Null
$pnp = Get-PnpDevice -Class Bluetooth | Where-Object { $_.FriendlyName -like $NameLike -and $_.InstanceId -match 'DEV_([0-9A-F]{12})' } | Select-Object -First 1
if (-not $pnp) { throw 'device not found' }
$null = $pnp.InstanceId -match 'DEV_([0-9A-F]{12})'
$addr = [Convert]::ToUInt64($Matches[1], 16)
$dev = Await ([Windows.Devices.Bluetooth.BluetoothDevice]::FromBluetoothAddressAsync($addr)) ([Windows.Devices.Bluetooth.BluetoothDevice])
if (-not $dev) { throw 'FromBluetoothAddressAsync failed' }
"before=$($dev.ConnectionStatus)"
if ($StatusOnly) { return }
$sw = [Diagnostics.Stopwatch]::StartNew()
$res = Await ($dev.GetRfcommServicesAsync([Windows.Devices.Bluetooth.BluetoothCacheMode]::Uncached)) ([Windows.Devices.Bluetooth.Rfcomm.RfcommDeviceServicesResult]) 45000
$sw.Stop()
if ($res) { "sdp=$($res.Error) services=$($res.Services.Count) ms=$($sw.ElapsedMilliseconds)" } else { "sdp=timeout ms=$($sw.ElapsedMilliseconds)" }
"after=$($dev.ConnectionStatus)"

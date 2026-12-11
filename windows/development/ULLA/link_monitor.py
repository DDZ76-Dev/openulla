"""Log Pro 3 link transitions (NTPods AAP session + Windows ACL status) once a second.

Used for the case-lid reconnect test (NEXT.md item 7): the user drops the link by
putting the buds in the case, then takes them out; the buds reconnect on their
own. Prints one JSON line per transition with a UTC timestamp. No addresses.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reconnect_test import pro3_connected  # noqa: E402

ACL = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$m=[System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'}|select -First 1
[Windows.Devices.Bluetooth.BluetoothDevice,Windows.Devices.Bluetooth,ContentType=WindowsRuntime]|Out-Null
$p=Get-PnpDevice -Class Bluetooth|?{$_.FriendlyName -like '*AirPods Pro 3' -and $_.InstanceId -match 'DEV_([0-9A-F]{12})'}|select -First 1
$null=$p.InstanceId -match 'DEV_([0-9A-F]{12})'
$d=$m.MakeGenericMethod([Windows.Devices.Bluetooth.BluetoothDevice]).Invoke($null,@([Windows.Devices.Bluetooth.BluetoothDevice]::FromBluetoothAddressAsync([Convert]::ToUInt64($Matches[1],16)))).Result
while($true){ [Console]::Out.WriteLine($d.ConnectionStatus); [Console]::Out.Flush(); Start-Sleep -Milliseconds 1000 }
"""


def main():
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 20
    acl = subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-Command", ACL],
        stdout=subprocess.PIPE, text=True, bufsize=1,
    )
    last = None
    end = time.monotonic() + minutes * 60
    try:
        while time.monotonic() < end:
            acl_state = acl.stdout.readline().strip()
            now = (acl_state, pro3_connected())
            if now != last:
                print(json.dumps({"utc": time.strftime("%H:%M:%S", time.gmtime()),
                                  "acl": now[0], "aap": now[1]}), flush=True)
                last = now
    finally:
        acl.kill()


if __name__ == "__main__":
    main()

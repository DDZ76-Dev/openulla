"""Log what happens to the Pro 3 audio route across an out-of-range walk.

Once a second, records transitions of:
  acl   - WinRT BluetoothDevice.ConnectionStatus (classic link)
  aap   - NTPods daemon session (events pipe: connected and not link_stale)
  a2dp  - MMDevice DeviceState of the "Headphones (<name>)" render endpoint
  hfp   - MMDevice DeviceState of the Hands-Free render endpoint
          (1 ACTIVE, 4 NOT_PRESENT, 8 UNPLUGGED)
and echoes key daemon.log lines (release / resume / rebuild / guard), with
Bluetooth addresses masked. One JSON line per change, UTC timestamps.

Usage: python range_monitor.py [minutes] [--name "AirPods Pro 3"]
Read-only: sends nothing to the buds or the Bluetooth stack.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import winreg
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ULLA"))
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

RENDER = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
PKEY_DEVICE_IFACE_NAME = "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"
DAEMON_LOG = Path(os.environ["LOCALAPPDATA"]) / "NTPods" / "daemon.log"
KEY_LINES = re.compile(
    r"releasing|resuming|handshake done|rebuild|reclaim|guard|auto connect|driver open FAILED|gave up"
)
MAC = re.compile(r"\b(0x)?[0-9a-fA-F]{12}\b|([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")


def endpoints(name):
    """{endpoint-guid: (kind, state)} for the render endpoints of `name`."""
    out = {}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, RENDER) as root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            guid = winreg.EnumKey(root, i)
            try:
                with winreg.OpenKey(root, guid + r"\Properties") as props:
                    dev = winreg.QueryValueEx(props, PKEY_DEVICE_IFACE_NAME)[0]
                with winreg.OpenKey(root, guid) as k:
                    state = winreg.QueryValueEx(k, "DeviceState")[0]
            except OSError:
                continue
            if name.casefold() not in str(dev).casefold():
                continue
            kind = "hfp" if "hands-free" in str(dev).casefold() else "a2dp"
            out[guid] = (kind, state & 0xF)
    return out


def live(states):
    """Old pairings leave NOT_PRESENT (4) endpoints behind; report the live one."""
    for s in (1, 8, 2):
        if s in states:
            return {1: "ACTIVE", 8: "UNPLUGGED", 2: "DISABLED"}[s]
    return "NOT_PRESENT" if states else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("minutes", nargs="?", type=float, default=20)
    ap.add_argument("--name", default="AirPods Pro 3")
    args = ap.parse_args()
    acl = subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-Command", ACL],
        stdout=subprocess.PIPE, text=True, bufsize=1,
    )
    log = open(DAEMON_LOG, "r", encoding="utf-8", errors="replace")
    log.seek(0, os.SEEK_END)
    last = None
    end = time.monotonic() + args.minutes * 60
    try:
        while time.monotonic() < end:
            acl_state = acl.stdout.readline().strip()
            eps = endpoints(args.name)
            a2dp = [s for k, s in eps.values() if k == "a2dp"]
            hfp = [s for k, s in eps.values() if k == "hfp"]
            now = {
                "acl": acl_state,
                "aap": pro3_connected(),
                "a2dp": live(a2dp),
                "hfp": live(hfp),
            }
            utc = time.strftime("%H:%M:%S", time.gmtime())
            if now != last:
                print(json.dumps({"utc": utc, **now}), flush=True)
                last = now
            for line in log.readlines():
                if KEY_LINES.search(line):
                    print(json.dumps({"utc": utc, "log": MAC.sub("<addr>", line.strip())}), flush=True)
    finally:
        acl.kill()


if __name__ == "__main__":
    main()

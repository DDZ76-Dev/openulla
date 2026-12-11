# Ask Windows' Bluetooth audio driver to (re)connect a paired headset, as the
# Settings "Connect" button does: KSPROPERTY_ONESHOT_RECONNECT on each of the
# device's KSCATEGORY_AUDIO filters. Prints only counts/results, never addresses.
# Usage: powershell.exe -NoProfile -File Invoke-BtAudioReconnect.ps1 [-Disconnect]
param([string]$NameLike = '*AirPods Pro 3', [switch]$Disconnect)
$ErrorActionPreference = 'Stop'
$pnp = Get-PnpDevice -Class Bluetooth | Where-Object { $_.FriendlyName -like $NameLike -and $_.InstanceId -match 'DEV_([0-9A-F]{12})' } | Select-Object -First 1
if (-not $pnp) { throw 'device not found' }
$null = $pnp.InstanceId -match 'DEV_([0-9A-F]{12})'
$addr = $Matches[1].ToLower()
Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class BtKs {
    [StructLayout(LayoutKind.Sequential)] struct SP_DEVICE_INTERFACE_DATA { public int cbSize; public Guid g; public int flags; public IntPtr r; }
    [DllImport("setupapi.dll", SetLastError=true)] static extern IntPtr SetupDiGetClassDevs(ref Guid g, IntPtr e, IntPtr h, int f);
    [DllImport("setupapi.dll", SetLastError=true)] static extern bool SetupDiEnumDeviceInterfaces(IntPtr s, IntPtr d, ref Guid g, int i, ref SP_DEVICE_INTERFACE_DATA o);
    [DllImport("setupapi.dll", SetLastError=true, CharSet=CharSet.Unicode)] static extern bool SetupDiGetDeviceInterfaceDetail(IntPtr s, ref SP_DEVICE_INTERFACE_DATA d, IntPtr buf, int size, out int req, IntPtr di);
    [DllImport("setupapi.dll")] static extern bool SetupDiDestroyDeviceInfoList(IntPtr s);
    [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)] static extern SafeFileHandle CreateFile(string n, uint a, uint s, IntPtr sa, uint c, uint f, IntPtr t);
    [DllImport("kernel32.dll", SetLastError=true)] static extern bool DeviceIoControl(SafeFileHandle h, uint code, byte[] inb, int inl, IntPtr outb, int outl, out int ret, IntPtr ov);
    public static List<string> Paths(string needle) {
        var res = new List<string>();
        Guid cat = new Guid("6994AD04-93EF-11D0-A3CC-00A0C9223196");
        IntPtr set = SetupDiGetClassDevs(ref cat, IntPtr.Zero, IntPtr.Zero, 0x12);
        var d = new SP_DEVICE_INTERFACE_DATA(); d.cbSize = Marshal.SizeOf(d);
        for (int i = 0; SetupDiEnumDeviceInterfaces(set, IntPtr.Zero, ref cat, i, ref d); i++) {
            int req; SetupDiGetDeviceInterfaceDetail(set, ref d, IntPtr.Zero, 0, out req, IntPtr.Zero);
            IntPtr buf = Marshal.AllocHGlobal(req);
            Marshal.WriteInt32(buf, IntPtr.Size == 8 ? 8 : 6);
            if (SetupDiGetDeviceInterfaceDetail(set, ref d, buf, req, out req, IntPtr.Zero)) {
                string p = Marshal.PtrToStringUni(buf + 4);
                if (p.ToLower().Contains(needle)) res.Add(p);
            }
            Marshal.FreeHGlobal(buf);
        }
        SetupDiDestroyDeviceInfoList(set);
        return res;
    }
    public static string Send(string path, uint id) {
        using (var h = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero)) {
            if (h.IsInvalid) return "open-err " + Marshal.GetLastWin32Error();
            byte[] p = new byte[24];
            Array.Copy(new Guid("7FA06C40-B8F6-4C7E-8556-E8C33A12E54D").ToByteArray(), p, 16);
            BitConverter.GetBytes(id).CopyTo(p, 16);
            BitConverter.GetBytes(1u).CopyTo(p, 20); // KSPROPERTY_TYPE_GET
            int ret;
            bool ok = DeviceIoControl(h, 0x2F0003, p, 24, IntPtr.Zero, 0, out ret, IntPtr.Zero);
            return ok ? "ok" : "ioctl-err " + Marshal.GetLastWin32Error();
        }
    }
}
'@
$paths = [BtKs]::Paths($addr)
"filters=$($paths.Count)"
$id = if ($Disconnect) { 1 } else { 0 }
$i = 0
foreach ($p in $paths) { $i++; "filter$i " + $(if ($p -match '110b|111e|a2dp|hfp') { $Matches[0] } else { '?' }) + ' ' + [BtKs]::Send($p, $id) }

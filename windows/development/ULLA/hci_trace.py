"""Decode connection/security HCI from a BthPort ETW trace (tracerpt XML or .etl).

Prints who initiated each ACL (local Create_Connection vs incoming
Connection_Request), authentication, link-key traffic (type only, never the
key), encryption mode (E0 vs AES-CCM) and remote Secure Connections feature
bits. Addresses are never printed. Usage: hci_trace.py trace.etl|trace.xml
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

CMDS = {
    0x0405: "Create_Connection (local pages remote)",
    0x0409: "Accept_Connection_Request",
    0x040A: "Reject_Connection_Request",
    0x040B: "Link_Key_Request_Reply",
    0x040C: "Link_Key_Request_Negative_Reply",
    0x0411: "Authentication_Requested",
    0x0413: "Set_Connection_Encryption",
    0x041C: "Read_Remote_Extended_Features",
    0x0406: "Disconnect",
}
LINK_KEY_TYPES = {
    0: "combination", 3: "debug", 4: "unauth P-192", 5: "auth P-192",
    6: "changed", 7: "unauth P-256 (SC)", 8: "auth P-256 (SC)",
}


def records(xml_text):
    for m in re.finditer(
        r'SystemTime="([^"]+)".*?<Data Name="BIP_Type">(\d+)</Data>.*?'
        r'<Data Name="BIP_Data">0x([0-9A-Fa-f]*)</Data>',
        xml_text, re.S,
    ):
        yield m.group(1)[11:23], int(m.group(2)), bytes.fromhex(m.group(3))


def decode(kind, data):
    if kind == 1 and len(data) >= 3:
        op = data[0] | data[1] << 8
        if op in CMDS:
            return f"CMD {CMDS[op]}"
    if kind != 2 or len(data) < 2:
        return None
    code, p = data[0], data[2:]
    if code == 0x03 and len(p) >= 11:
        return (f"EVT Connection_Complete status={p[0]:#04x} handle={p[1] | p[2] << 8:#05x}"
                f" link={'ACL' if p[9] == 1 else p[9]} enc={p[10]}")
    if code == 0x04 and len(p) >= 10:
        return f"EVT Connection_Request (REMOTE PAGED US) link={p[9]}"
    if code == 0x05 and len(p) >= 4:
        return f"EVT Disconnection_Complete handle={p[1] | p[2] << 8:#05x} reason={p[3]:#04x}"
    if code == 0x06 and len(p) >= 3:
        return f"EVT Authentication_Complete status={p[0]:#04x}"
    if code == 0x08 and len(p) >= 4:
        mode = {0: "off", 1: "E0 (or AES-CCM on LE)", 2: "AES-CCM (BR/EDR SC)"}.get(p[3], p[3])
        return f"EVT Encryption_Change status={p[0]:#04x} handle={p[1] | p[2] << 8:#05x} {mode}"
    if code == 0x59 and len(p) >= 5:
        mode = {0: "off", 1: "E0", 2: "AES-CCM (BR/EDR SC)"}.get(p[3], p[3])
        return f"EVT Encryption_Change_v2 status={p[0]:#04x} {mode} key_size={p[4]}"
    if code == 0x17:
        return "EVT Link_Key_Request"
    if code == 0x18 and len(p) >= 23:
        return f"EVT Link_Key_Notification type={LINK_KEY_TYPES.get(p[22], p[22])}"
    if code == 0x30 and len(p) >= 3:
        return f"EVT Encryption_Key_Refresh_Complete status={p[0]:#04x}"
    if code == 0x23 and len(p) >= 13:
        page, feats = p[3], int.from_bytes(p[5:13], "little")
        extra = ""
        if page == 1:
            extra = f" SC_host={feats >> 3 & 1} SSP_host={feats & 1}"
        if page == 2:
            extra = f" SC_controller={feats >> 8 & 1} ping={feats >> 9 & 1}"
        return f"EVT Remote_Ext_Features page={page}/{p[4]}{extra}"
    if code == 0x0F and len(p) >= 4:
        op = p[2] | p[3] << 8
        if op in CMDS:
            return f"EVT Command_Status status={p[0]:#04x} for {CMDS[op]}"
    return None


def main():
    path = Path(sys.argv[1])
    if path.suffix.lower() == ".etl":
        out = Path(tempfile.gettempdir()) / (path.stem + ".hci.xml")
        subprocess.run(["tracerpt", str(path), "-o", str(out), "-of", "XML", "-y"],
                       capture_output=True, check=True)
        path = out
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
    for when, kind, data in records(text):
        line = decode(kind, data)
        if line:
            print(when, line)


if __name__ == "__main__":
    main()

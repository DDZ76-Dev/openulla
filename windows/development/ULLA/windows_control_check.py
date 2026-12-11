"""Check Windows SDP and native L2CAP connect results without sending AAP messages."""

import argparse
import ctypes as c
import json
import os
import re
import select
import socket
import struct
import sys
from pathlib import Path

TOOLS = (
    Path(__file__).resolve().parents[2]
    / "repos/airpods5-ulla-research/windows-ax200/windows-native"
)


def connect_only(peer, psm):
    winsock = c.WinDLL("ws2_32")
    winsock.connect.argtypes = [c.c_size_t, c.c_void_p, c.c_int]
    address = struct.pack("<HQ16sI", 32, peer, bytes(16), psm)
    with socket.socket(32, socket.SOCK_STREAM, 0x100) as channel:
        channel.setblocking(False)
        rc = winsock.connect(channel.fileno(), address, len(address))
        initial = winsock.WSAGetLastError() if rc else 0
        result = initial
        if initial == 10035:
            _, ready, errors = select.select([], [channel], [channel], 5)
            result = (
                channel.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if ready or errors
                else "timeout"
            )
    return {"psm": hex(psm), "wsa_initial": initial, "wsa_final": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--peer",
        default=os.environ.get("ULLA_TEST_PEER"),
        help="paired AirPods BR/EDR address, or set ULLA_TEST_PEER",
    )
    args = parser.parse_args()
    peer = re.sub(r"[:-]", "", args.peer or "")
    if sys.platform != "win32" or not re.fullmatch(r"[0-9a-fA-F]{12}", peer):
        parser.error("requires Windows and a paired peer address")
    sys.path.insert(0, str(TOOLS))
    from windows_sdp import query

    try:
        sdp = query(peer)
        sdp.pop("peer", None)
    except OSError as error:
        sdp = {"winerror": error.winerror}
    tests = []
    for psm in (1, 0x1001):
        try:
            tests.append(connect_only(int(peer, 16), psm))
        except OSError as error:
            tests.append({"psm": hex(psm), "winerror": error.winerror})
    print(
        json.dumps(
            {"remote_sdp": sdp, "connect_only": tests, "application_bytes_sent": 0},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

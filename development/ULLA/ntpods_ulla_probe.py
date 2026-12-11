"""Bounded ULLA start and cleanup over the installed NTPods Rust daemon's L2CAP proxy."""

import argparse
import ctypes
import json
import os
import queue
import struct
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from openulla_path import openulla_path

sys.path.insert(0, openulla_path(prefer="openulla-original"))
from openulla import aap
import uhi_model

PIPE = r"\\.\pipe\NTPods-"
LENGTH = struct.Struct("<H")
# ULLA session replies, plus the 0x20-0x2F group around AAP 0x25 (start 5G scan).
OBSERVED = {0x37, 0x39, 0x3B, 0x3D, 0x3E, 0x3F, 0x41, 0x51, 0x52} | set(range(0x20, 0x30))


def local_radio_address():
    """The first local Bluetooth radio's address, as 6 bytes LSB-first."""
    bthprops = ctypes.WinDLL("bthprops.cpl")

    class RadioInfo(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_ulong), ("address", ctypes.c_ulonglong),
                    ("szName", ctypes.c_wchar * 248), ("ulClassofDevice", ctypes.c_ulong),
                    ("lmpSubversion", ctypes.c_ushort), ("manufacturer", ctypes.c_ushort)]

    bthprops.BluetoothFindFirstRadio.restype = ctypes.c_void_p
    bthprops.BluetoothFindFirstRadio.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    bthprops.BluetoothGetRadioInfo.restype = ctypes.c_ulong
    bthprops.BluetoothGetRadioInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    bthprops.BluetoothFindRadioClose.argtypes = [ctypes.c_void_p]
    ctypes.windll.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    params = (ctypes.c_ulong * 1)(4)
    radio = ctypes.c_void_p()
    find = bthprops.BluetoothFindFirstRadio(params, ctypes.byref(radio))
    if not find:
        raise OSError("no local Bluetooth radio found")
    try:
        info = RadioInfo(dwSize=ctypes.sizeof(RadioInfo))
        if bthprops.BluetoothGetRadioInfo(radio, ctypes.byref(info)) != 0:
            raise OSError("BluetoothGetRadioInfo failed")
        return info.address.to_bytes(8, "little")[:6]
    finally:
        ctypes.windll.kernel32.CloseHandle(radio)
        bthprops.BluetoothFindRadioClose(find)


def build_start5g(address_kind, address_order, allowed_bands, band, key=None):
    """AAP 0x25 request. ``address_kind`` is 'local', 'zero' or 12 hex digits
    (written most-significant first). ``address_order`` 'msb' or 'lsb' decides
    the byte order on the wire, which is not yet confirmed from firmware."""
    if address_kind == "local":
        lsb_first = local_radio_address()
    elif address_kind == "zero":
        lsb_first = bytes(6)
    else:
        lsb_first = bytes.fromhex(address_kind.replace(":", ""))[::-1]
        if len(lsb_first) != 6:
            raise ValueError("address must be 6 bytes")
    wire = lsb_first[::-1] if address_order == "msb" else lsb_first
    if not 0 <= band <= 7:
        raise ValueError("band index must be 0..7")
    if key is not None and key == bytes(16):
        # Pro 3 9B47 rkof 0xe40bc: an all-zero key means "use the stored key";
        # with none stored, the firmware asserts (0x1cc820). Never send it.
        raise ValueError("all-zero key would trigger a firmware assert on the buds")
    return uhi_model.Start5GScan(wire, allowed_bands, 1 << band,
                                 key if key is not None else os.urandom(16))


def connect(name, mode):
    path = PIPE + name
    wait = ctypes.WinDLL("kernel32", use_last_error=True).WaitNamedPipeW
    wait.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong]
    if not wait(path, 2000):
        raise ctypes.WinError(ctypes.get_last_error())
    return open(path, mode, buffering=4096)


def require_connected():
    result = queue.Queue()

    def get_state():
        try:
            with connect("events", "rb") as pipe:
                for line in pipe:
                    event = json.loads(line)
                    if event.get("event") == "state":
                        result.put(event)
                        return
            result.put(None)
        except (OSError, ValueError) as error:
            result.put(error)

    threading.Thread(target=get_state, daemon=True).start()
    try:
        state = result.get(timeout=3)
    except queue.Empty as error:
        raise RuntimeError("daemon did not supply a state snapshot") from error
    if isinstance(state, Exception):
        raise state
    if (
        not state
        or not state.get("connected")
        or state.get("link_stale")
        or "airpods pro 3" not in state.get("dev_name", "").casefold()
    ):
        raise RuntimeError("daemon must report a current AirPods Pro 3 AAP connection")


def parse_frame(frame):
    """Return (opcode, body) for an AAP service-4 data frame, else None."""
    if len(frame) >= 6 and frame[:4] == b"\x04\0\x04\0":
        (opcode,) = LENGTH.unpack_from(frame, 4)
        return opcode, frame[6:]
    return None


def status_of(opcode, body):
    """The 32-bit status of a ULLA reply opcode, else None."""
    if opcode in (0x37, 0x39, 0x3B, 0x3D, 0x41) and len(body) == 4:
        return int.from_bytes(body, "little")
    return None


DUMP = set()  # opcodes whose bodies are kept (local captures only)


def read_frames(incoming, ready, everything):
    try:
        with connect("l2cap-rx", "rb") as pipe:
            ready.put(None)
            while prefix := pipe.read(LENGTH.size):
                (size,) = LENGTH.unpack(prefix)
                frame = pipe.read(size)
                if len(frame) != size:
                    break
                now = time.monotonic()
                parsed = parse_frame(frame)
                if parsed is None:
                    everything.append((now, None, len(frame), None))
                    continue
                opcode, body = parsed
                everything.append((now, opcode, len(body), body.hex() if opcode in DUMP else None))
                if opcode in OBSERVED:
                    incoming.put((now, opcode, body))
    except (OSError, ValueError, struct.error) as error:
        ready.put(error)


def watch_state(changes):
    """Record daemon connected/link_stale transitions, without names or addresses."""
    last = None
    try:
        with connect("events", "rb") as pipe:
            for line in pipe:
                event = json.loads(line)
                if event.get("event") != "state":
                    continue
                now = (bool(event.get("connected")), bool(event.get("link_stale")))
                if now != last:
                    changes.append((time.monotonic(), *now))
                    last = now
    except (OSError, ValueError):
        pass


def probe(mode, stop=True, observe=0.0, start5g=None, start5g_info=None):
    require_connected()
    incoming = queue.Queue()
    ready = queue.Queue()
    everything = []
    changes = []
    threading.Thread(target=watch_state, args=(changes,), daemon=True).start()
    threading.Thread(
        target=read_frames, args=(incoming, ready, everything), daemon=True
    ).start()
    error = ready.get(timeout=3)
    if error:
        raise error
    timeline = []

    def send(pipe, payload):
        pipe.write(LENGTH.pack(len(payload)) + payload)
        pipe.flush()
        timeline.append(
            {
                "direction": "proxy_tx",
                "elapsed_ms": round((time.monotonic() - t0) * 1000),
                "opcode": hex(LENGTH.unpack_from(payload, 4)[0]),
            }
        )

    def collect_until(deadline, desired=None):
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                received, opcode, body = incoming.get(timeout=remaining)
            except queue.Empty:
                return None
            if received < t0:
                continue
            row = {
                "direction": "proxy_rx",
                "elapsed_ms": round((received - t0) * 1000),
                "opcode": hex(opcode),
                "body_bytes": len(body),
            }
            status = status_of(opcode, body)
            if status is not None:
                row["status"] = status
            timeline.append(row)
            if opcode == desired and "status" in row:
                return row["status"]

    def ms(when):
        return round((when - t0) * 1000)

    def summary():
        return {
            "all_rx_opcodes": [
                {"elapsed_ms": ms(w), "opcode": None if o is None else hex(o), "bytes": n,
                 **({"body_hex": h} if h else {})}
                for w, o, n, h in everything if w >= t0
            ],
            "daemon_state_changes": [
                {"elapsed_ms": ms(w), "connected": c, "link_stale": s}
                for w, c, s in changes
            ],
        }

    with connect("l2cap-tx", "wb") as pipe:
        t0 = time.monotonic()
        if start5g is not None:
            # AAP 0x25 has no known stop; the buds' own timeout ends it.
            send(pipe, start5g.frame())
            collect_until(t0 + max(observe, 10.0))
            return {"request": "start_5g_scan", **(start5g_info or {}),
                    "observe_s": max(observe, 10.0), "timeline": timeline, **summary()}
        if mode is None:  # control: attach and observe only, send nothing
            collect_until(t0 + max(observe, 1.0))
            return {
                "mode": None,
                "observe_s": observe,
                "all_rx_opcodes": [
                    {"elapsed_ms": round((w - t0) * 1000),
                     "opcode": None if o is None else hex(o), "bytes": n}
                    for w, o, n, _ in everything if w >= t0
                ],
                "daemon_state_changes": [
                    {"elapsed_ms": round((w - t0) * 1000), "connected": c, "link_stale": s}
                    for w, c, s in changes
                ],
            }
        send(pipe, aap.start_session(mode))
        start_status = None
        ready_status = None
        try:
            start_status = collect_until(t0 + 3, 0x37)
            if start_status == 0:
                ready_status = collect_until(t0 + 5, 0x41)
        finally:
            if stop and start_status in (None, 0):
                send(pipe, aap.stop_session())
                collect_until(time.monotonic() + 2, 0x3D)
        if observe > 0:
            collect_until(t0 + observe)

    def ms(when):
        return round((when - t0) * 1000)

    return {
        "mode": mode,
        "sent_stop": stop and start_status in (None, 0),
        "observe_s": observe,
        "start_status": start_status,
        "ready_status": ready_status,
        "timeline": timeline,
        "all_rx_opcodes": [
            {"elapsed_ms": ms(w), "opcode": None if o is None else hex(o), "bytes": n}
            for w, o, n, _ in everything
            if w >= t0
        ],
        "daemon_state_changes": [
            {"elapsed_ms": ms(w), "connected": c, "link_stale": s}
            for w, c, s in changes
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", type=int, choices=(0, 1), default=0)
    parser.add_argument(
        "--no-stop", action="store_true", help="do not send 0x3C after the start"
    )
    parser.add_argument(
        "--observe", type=float, default=0.0,
        help="keep recording inbound opcodes and daemon state for this many seconds",
    )
    parser.add_argument(
        "--send-nothing", action="store_true",
        help="control run: attach to the proxy and observe without sending",
    )
    parser.add_argument(
        "--start5g", action="store_true",
        help="send AAP 0x25 'start 5G scan' with a fresh random key instead of 0x36",
    )
    parser.add_argument(
        "--address", default="local",
        help="0x25 address: 'local' (this PC's radio), 'zero', or 12 hex digits",
    )
    parser.add_argument("--address-order", choices=("msb", "lsb"), default="msb",
                        help="byte order of the address on the wire (unconfirmed)")
    parser.add_argument("--allowed-bands", type=lambda v: int(v, 0), default=0x07,
                        help="allowedBands mask: bit0 ISM 2.4, bit1 UNII-1, bit2 UNII-3, bit3 UNII-4 (rejected), bits4-7 UNII-5a-d (US Pro 3: 0x07)")
    parser.add_argument("--band", type=int, default=1,
                        help="band index, same numbering as the mask; sent as 1 << band (1 = UNII-1)")
    parser.add_argument("--dump-opcodes", default="",
                        help="comma-separated opcodes whose bodies are saved (local use only)")
    parser.add_argument("--out", type=Path, help="also write the JSON result here")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("requires the running Windows NTPods daemon")
    mode = None if args.send_nothing else args.mode
    DUMP.update(int(x, 0) for x in args.dump_opcodes.split(",") if x.strip())
    start5g = info = None
    if args.start5g:
        start5g = build_start5g(args.address, args.address_order, args.allowed_bands, args.band)
        # The key and the address are not recorded.
        info = {"address_kind": args.address if args.address in ("local", "zero") else "explicit",
                "address_order": args.address_order, "allowed_bands": hex(args.allowed_bands),
                "band_bit": hex(1 << args.band), "key": "random, not recorded"}
    result = probe(mode, stop=not args.no_stop, observe=args.observe,
                   start5g=start5g, start5g_info=info)
    result["utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    text = json.dumps(result, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()

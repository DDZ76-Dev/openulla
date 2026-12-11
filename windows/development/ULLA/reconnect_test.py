"""Reconnect timing after a Bluetooth radio cycle, with and without a prior AAP 0x25.

Question (NEXT.md item 7): after 0x25 puts the Pro 3 into UBO mode 2, does
Windows (2.4 GHz only) still get the buds back after the link drops? A
consistent failure or delay only after 0x25 would be hardware evidence that
the buds move their page scan (or their own reconnect pages) to 5 GHz.

Each cycle: [optional 0x25 via ntpods_ulla_probe.py] -> disconnect -> wait
-> SDP page + audio reconnect -> poll the NTPods daemon until it reports an
AirPods Pro 3 AAP connection (or time out). No addresses or keys are recorded.

Disconnect methods:
  profiles (default): daemon "disconnect" (drops the AAP session, turns the
    A2DP/HFP services off) plus the KS one-shot disconnect; reconnect with the
    KS one-shot reconnect plus daemon "connect".
  radio: Bluetooth radio Off/On. DO NOT USE with the NTPods AAP driver: on
    2026-12-11 (twice) a radio restart left the AAP devnode in
    CM_PROB_DRIVER_FAILED_PRIOR_UNLOAD -> CM_PROB_NEED_RESTART, curable
    only by a reboot.
"""

import argparse
import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ntpods_ulla_probe import connect  # noqa: E402

RADIO = HERE / "Set-BluetoothRadio.ps1"
RECONNECT = HERE / "Invoke-BtAudioReconnect.ps1"
PAGE = HERE / "Invoke-BtPage.ps1"


def ps(script, *args, timeout=90):
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(script), *args],
        capture_output=True, text=True, timeout=timeout,
    )
    return (out.stdout + out.stderr).strip()


def radio(state):
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(RADIO), "-State", state],
        capture_output=True, text=True, timeout=60,
    )
    text = (out.stdout + out.stderr).strip()
    if out.returncode or f"state={state}" not in text:
        raise RuntimeError(f"radio {state} failed: {text}")
    return text


def pro3_connected():
    """One daemon state snapshot: True if a current Pro 3 AAP link exists."""
    result = queue.Queue()

    def get():
        try:
            with connect("events", "rb") as pipe:
                for line in pipe:
                    event = json.loads(line)
                    if event.get("event") == "state":
                        result.put(event)
                        return
        except (OSError, ValueError):
            pass
        result.put(None)

    threading.Thread(target=get, daemon=True).start()
    try:
        state = result.get(timeout=3)
    except queue.Empty:
        return False
    return bool(
        state
        and state.get("connected")
        and not state.get("link_stale")
        and "airpods pro 3" in state.get("dev_name", "").casefold()
    )


def wait_connected(timeout):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        if pro3_connected():
            return round(time.monotonic() - start, 1)
        time.sleep(0.5)
    return None


def send_0x25(band):
    out = subprocess.run(
        [sys.executable, str(HERE / "ntpods_ulla_probe.py"), "--start5g",
         "--allowed-bands", "0x07", "--band", str(band), "--observe", "3"],
        capture_output=True, text=True, timeout=120,
    )
    try:
        result = json.loads(out.stdout)
    except ValueError:
        return {"error": (out.stdout + out.stderr)[-400:]}
    keep = ("sent", "replies", "inbound", "events", "state_changes", "summary")
    return {k: result[k] for k in keep if k in result} or result


def daemon_cmd(name):
    with connect("cmds", "wb") as pipe:
        pipe.write(json.dumps({"cmd": name}).encode() + b"\n")
        pipe.flush()


def cycle(label, band, off_s, timeout, method="profiles"):
    row = {"label": label, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if not pro3_connected():
        row["skipped"] = "Pro 3 not connected at start"
        return row
    if band is not None:
        row["start5g"] = send_0x25(band)
        time.sleep(2)
        row["connected_after_0x25"] = pro3_connected()
    if method == "radio":
        radio("Off")
        time.sleep(off_s)
        radio("On")
        time.sleep(3)
    else:
        daemon_cmd("disconnect")
        row["audio_disconnect"] = ps(RECONNECT, "-Disconnect").replace("\n", " ").replace("\r", "")
        time.sleep(off_s)
        row["connected_while_off"] = pro3_connected()
        daemon_cmd("connect")
    t0 = time.monotonic()
    # Windows does not reconnect a headset by itself after a radio cycle:
    # 1) an uncached SDP query proves a 2.4 GHz page reaches the buds,
    # 2) the A2DP one-shot reconnect (what Settings "Connect" does).
    row["sdp_page"] = ps(PAGE).replace("\n", " ").replace("\r", "")
    row["audio_reconnect"] = ps(RECONNECT).replace("\n", " ").replace("\r", "")
    left = timeout - (time.monotonic() - t0)
    waited = wait_connected(max(left, 5))
    row["reconnect_s"] = None if waited is None else round(time.monotonic() - t0, 1)
    if row["reconnect_s"] is None:  # one retry of the audio reconnect
        row["audio_reconnect_retry"] = ps(RECONNECT).replace("\n", " ").replace("\r", "")
        waited = wait_connected(30)
        row["reconnect_retry_s"] = waited
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--with-0x25", type=int, default=3, help="cycles preceded by 0x25")
    ap.add_argument("--baseline", type=int, default=1)
    ap.add_argument("--band", type=int, default=1)
    ap.add_argument("--off", type=float, default=5.0, help="seconds the radio stays off")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--method", choices=("profiles", "radio"), default="profiles")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    rows = []
    plan = [("baseline", None)] * args.baseline + [("0x25", args.band)] * args.with_0x25
    plan += [("baseline-after", None)]
    try:
        for label, band in plan:
            row = cycle(label, band, args.off, args.timeout, args.method)
            rows.append(row)
            print(json.dumps(row), flush=True)
            if row.get("reconnect_s") is None and "skipped" not in row:
                print("no reconnect within timeout; stopping", flush=True)
                break
            time.sleep(10)
    finally:
        if args.method == "radio":
            radio("On")  # never leave the radio off
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()

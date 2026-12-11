"""Differential ACIB and PHYB register replay for the Classic receive path."""

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

from replay_sink import RAM, run
from unicorn import UC_ARCH_ARM, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R4, UC_ARM_REG_R5

PHY_PAGE = 0x4D154000
PHY_SHARED = PHY_PAGE + 0x38
RX_LATCH = 0x52614024
REPLAY = (
    Path(__file__).resolve().parents[2]
    / "repos/airpods5-ulla-research/post74-radio/stage2-protocol"
)
PHYB = {
    "24M372": (
        "work/vision/phyb",
        "1aa3982191a8f27c2272a11f1cbd358f9d589185fe7960418f7fe0720e89c7ad",
        0,
    ),
    "9B47": (
        "work/receiver/assets/9B47/phyb.bin",
        "ff091af4055ef1b8255aa53badb4923aa70d36baa2c27cff85a79573f63a8751",
        4,
    ),
}


def phy_probe(path, digest, delta):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"unexpected PHYB image {path}")
    cpu = Uc(UC_ARCH_ARM, UC_MODE_MCLASS | UC_MODE_THUMB)
    cpu.mem_map(0, (len(data) + 4095) & ~4095)
    cpu.mem_write(0, data)
    cpu.mem_map(RAM, 4096)
    cpu.mem_map(PHY_PAGE, 4096)
    cpu.mem_map(0x4D280000, 0x10000)

    def put(address, value):
        cpu.mem_write(address, struct.pack("<I", value))

    def get(address):
        return struct.unpack("<I", cpu.mem_read(address, 4))[0]

    writes = []

    def watch(core, _, address, size, value, __):
        writes.append((core.reg_read(UC_ARM_REG_PC), address, size, value))

    cpu.hook_add(UC_HOOK_MEM_WRITE, watch, begin=PHY_PAGE, end=PHY_PAGE + 4095)
    samples = []
    for value in (0, 1):
        put(PHY_SHARED, 0x281A1235)
        writes.clear()
        run(cpu, 0x3654 + delta, value)
        expected = (0x281A1235 | (1 << 25)) & ~(1 << 26) | (value << 26)
        if get(PHY_SHARED) != expected or get(0x4D2892C4) != value:
            raise ValueError("unexpected PHYB shared-register setter")
        samples.append({"argument": value, "writes": writes.copy()})

    # A transient PHYB setup caches the former +0x08 word, replaces two fields,
    # and optionally pulses +0x38 bit 24. Nearby code restores the saved +0x08.
    transient = []
    for enabled in (0, 1):
        for channel in (0, 3, 40, 126):
            put(PHY_PAGE + 8, 0xF5EABCD1)
            put(PHY_SHARED, 1 << 24)
            put(0x4D28A5C8, RAM + 0x100)
            cpu.mem_write(RAM + 0x100, bytes([channel]))
            cpu.mem_write(0x4D28A99C, bytes([5]))
            cpu.mem_write(0x4D28A9C5, bytes([enabled]))
            cpu.reg_write(UC_ARM_REG_R4, 0x4D28A99C)
            cpu.reg_write(UC_ARM_REG_R5, PHY_PAGE)
            writes.clear()
            run(cpu, 0x161E + delta, stop=0x1660 + delta)
            expected = (0xF5EABCD1 & 0xFFC7FF80) | (5 << 19)
            if enabled:
                expected |= (channel - 3) & 127
            if get(PHY_PAGE + 8) != expected or get(0x4D28A98C) != 0xF5EABCD1:
                raise ValueError("unexpected PHYB transient register setup")
            pulse = [word for _, addr, _, word in writes if addr == PHY_SHARED]
            if pulse != ([0, 1 << 24] if enabled else []):
                raise ValueError("unexpected PHYB register strobe")
            transient.append(
                {"enabled": bool(enabled), "input": channel, "writes": writes.copy()}
            )
    # Replay only the high-level teardown's restore sequence.
    cpu.reg_write(UC_ARM_REG_R4, PHY_PAGE)
    writes.clear()
    run(cpu, 0x1A54 + delta, 0, stop=0x1A66 + delta)
    if get(PHY_PAGE + 8) != 0xF5EABCD1:
        raise ValueError("PHYB did not restore the saved word")
    return {
        "sha256": digest,
        "bit25_bit26_setter": samples,
        "temporary_low7_setup": transient,
        "restore_writes": writes,
    }


def acib_probe(bench, entry):
    result = {}
    for selector in (6, 9, 10):
        modifier = 0xA0000000 if selector == 9 else 0
        base_writes = None
        for value in (0, *(1 << i for i in range(32)), 0xFFFFFFFF, 0x89ABCDEF):
            controller = bench()
            controller.put(PHY_SHARED, value)
            cfg = controller.data + 0x400
            controller.cpu.mem_write(cfg + 0x14, struct.pack("<IBB", selector, 2, 40))
            controller.put(cfg + 8, 0xAF440D26)
            if controller.call(entry, 0, cfg):
                raise RuntimeError("ACIB RX task setup returned an error")
            writes = {
                int(row["address"], 16): int(row["value"], 16)
                for row in controller.events
                if row["op"] == "W"
            }
            mask = 0x1FFFFFFF if selector == 9 else 0xFFFFFFFF
            if writes.pop(RX_LATCH) != (value & mask) | modifier:
                raise ValueError(
                    f"selector {selector}: unexpected shared-register forwarding"
                )
            if base_writes is None:
                base_writes = writes
            elif writes != base_writes:
                raise ValueError(
                    f"selector {selector}: another MMIO destination changed"
                )
        result[selector] = {
            "vectors": 35,
            "latch_or": hex(modifier),
            "latch_preserve_mask": hex(mask),
            "fixed_writes": {hex(k): hex(v) for k, v in base_writes.items()},
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "fixtures", type=Path, help="companion ULLA_APPLE_FW_DIR fixture layout"
    )
    args = parser.parse_args()
    os.environ["ULLA_APPLE_FW_DIR"] = str(args.fixtures.resolve())
    sys.path.insert(0, str(REPLAY))
    from firmware import Bench

    report = {}
    for build, rx_entry in (("24M372", 0x972F0), ("9B47", 0x976BC)):
        name, digest, delta = PHYB[build]
        report[build] = {
            "acib_rx": acib_probe(lambda build=build: Bench(build), rx_entry),
            "phyb": phy_probe(args.fixtures / name, digest, delta),
        }
    if report["24M372"]["acib_rx"] != report["9B47"]["acib_rx"]:
        raise ValueError("Vision Pro and AirPods Pro 3 RX register programs disagree")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

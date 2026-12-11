"""Replay the first RKOF session gate in the Max 2 and Pro 3 9B47 images."""

import argparse
import hashlib
import struct
from pathlib import Path

from replay_sink import RAM, run
from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
from unicorn.arm_const import UC_ARM_REG_R0

MODELS = {
    "6a6f02548944c47c03aedef136a103975d555e6c62001a4c4ba08f528b734705": (
        "Max 2",
        0x26AA4,
        0x26B70,
        (0x1B2358, 0x1B241A),
    ),
    "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd": (
        "Pro 3",
        0x33904,
        0x339D0,
        (0x1CC826, 0x1CC8CE),
    ),
}


def verify(image):
    digest = hashlib.sha256(image).hexdigest()
    if digest not in MODELS:
        raise ValueError(f"unsupported RKOF digest {digest}")
    model, start, pool, logs = MODELS[digest]
    sibling, manager = struct.unpack_from("<II", image, pool)
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0, (len(image) + 0xFFF) & ~0xFFF)
    uc.mem_write(0, image)
    uc.mem_map(RAM, 0x1000)
    uc.mem_map(manager & ~0xFFF, 0x2000)
    for log in logs:
        uc.mem_write(log, b"\x70\x47")
    address = bytes.fromhex("665544332211")
    for state in (0, 4, 5, 6):
        for peer_active in (0, 1):
            uc.mem_write(sibling + 4, bytes([state]))
            uc.mem_write(sibling + 0x18, struct.pack("<I", peer_active))
            uc.mem_write(sibling + 0x20, address)
            uc.mem_write(manager, bytes(0x100))
            if state < 5:
                # Observe the exact reply argument, before the AAP send.
                run(uc, start, stop=start + 0x2C)
                if uc.reg_read(UC_ARM_REG_R0) != 0x1776 or uc.mem_read(
                    manager + 0x24, 4
                ) != struct.pack("<I", 1):
                    raise RuntimeError(
                        f"{model}: unexpected inactive-transport outcome"
                    )
            else:
                # Observe the peer argument before resolving it to an ACL handle.
                run(uc, start, stop=start + 0x52)
                mode = 2 if peer_active else 3
                if (
                    uc.reg_read(UC_ARM_REG_R0) != manager + 0x3D
                    or uc.mem_read(manager + 0x3D, 6) != address
                    or uc.mem_read(manager, 4) != struct.pack("<I", mode)
                ):
                    raise RuntimeError(f"{model}: unexpected active-transport outcome")
    print(f"AirPods {model}: 8 initial session gate cases matched at {start:#x}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rkof", type=Path, nargs="+")
    args = parser.parse_args()
    for path in args.rkof:
        verify(path.read_bytes())


if __name__ == "__main__":
    main()

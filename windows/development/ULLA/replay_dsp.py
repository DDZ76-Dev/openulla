"""Verify Classic v1.1 type-3 DSP receive using an isolated local ring buffer."""

import argparse
import hashlib
import random
import struct
from pathlib import Path

from classic_media import SAMPLES, build_type3_record
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_LR,
    UC_ARM64_REG_PC,
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X4,
)

IMAGES = {
    "ff7287cc4f66c55c17379dcf533abe71c7e042d257c1d224a68ca9804138b8cf": (
        "AirPods 5",
        0x8D218,
    ),
    "eb962cadd0088899694ad335f5332f73b7c6e31e5c824c43062a5411fabfb53e": (
        "AirPods Max 2",
        0x9C410,
    ),
    "c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf": (
        "AirPods Pro 3",
        0xA186C,
    ),
}
RAM = 0x3000000
END = RAM + 0x8000
STATE, RECORD, POINTERS, DEST, SCRATCH, STATUS = [RAM + i * 0x1000 for i in range(6)]


def verify(blob):
    digest = hashlib.sha256(blob).hexdigest()
    if digest not in IMAGES:
        raise ValueError(f"unsupported SBD1 digest {digest}")
    model, entry = IMAGES[digest]
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.mem_map(0, (len(blob) + 0xFFF) & ~0xFFF)
    uc.mem_write(0, blob)
    uc.mem_map(RAM, 0x9000)
    rng = random.Random(47)
    edge = [-(1 << 19), -1, 0, 1, (1 << 19) - 1]
    for index in range(256):
        samples = edge + [
            rng.randrange(-(1 << 19), 1 << 19) for _ in range(SAMPLES - len(edge))
        ]
        clock = rng.getrandbits(25)
        phase = index % 2
        uc.mem_write(
            RECORD,
            build_type3_record(samples, clock - phase, phase, unused_word=0x55555),
        )
        uc.mem_write(POINTERS, struct.pack("<Q", RECORD))
        state = bytearray(0x350)
        for offset, value in {
            0x23C: 16,
            0x24C: SAMPLES,
            0x250: 1,
            0x258: clock,
            0x268: SAMPLES,
            0x278: 1,
            0x284: 1,
            0x2BC: 0x11,
            0x2C4: 0xF,
        }.items():
            struct.pack_into("<I", state, offset, value)
        struct.pack_into("<Q", state, 0x270, POINTERS)
        uc.mem_write(STATE, bytes(state))
        for register, value in {
            UC_ARM64_REG_X0: STATE,
            UC_ARM64_REG_X1: DEST,
            UC_ARM64_REG_X3: SCRATCH,
            UC_ARM64_REG_X4: STATUS,
            UC_ARM64_REG_SP: RAM + 0x7F00,
            UC_ARM64_REG_LR: END,
        }.items():
            uc.reg_write(register, value)
        uc.emu_start(entry, END, count=10_000)
        if uc.reg_read(UC_ARM64_REG_PC) != END:
            raise RuntimeError(f"{model}: DSP did not return")
        result = uc.mem_read(DEST, 4 * SAMPLES)
        expected = struct.pack(f"<{SAMPLES}f", *(value / 2**19 for value in samples))
        if result != expected:
            raise RuntimeError(
                f"{model}: wrong sample bits in vector {index}, phase {phase}"
            )
    print(f"{model}: {256 * SAMPLES:,} signed 20-bit samples matched at {entry:#x}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sbd1", type=Path, nargs="+")
    args = parser.parse_args()
    for path in args.sbd1:
        verify(path.read_bytes())


if __name__ == "__main__":
    main()

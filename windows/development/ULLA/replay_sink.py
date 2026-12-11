"""Replay selected State-0 sink routines from the shared 9B47 ACIB."""

import argparse
import hashlib
import random
import struct
import sys
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openulla_path import openulla_path  # noqa: E402

sys.path.insert(0, openulla_path("tools"))
from vision_classic_baseband import (
    advance_hop_prng,
    build_auxiliary_block,
    seed_hop_matrix,
)

SHA = "c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047"
RAM = 0x20000000
RETURN = 0x28000000
R = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)


def run(uc, function, *arguments, stop=RETURN):
    for register, argument in zip(R, arguments):
        uc.reg_write(register, argument)
    uc.reg_write(UC_ARM_REG_SP, RAM + 0xF00)
    uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
    uc.emu_start(function | 1, stop, count=4096)
    from unicorn.arm_const import UC_ARM_REG_PC

    if uc.reg_read(UC_ARM_REG_PC) != stop:
        raise RuntimeError(f"execution at {function:#x} never reached {stop:#x}")
    return uc.reg_read(UC_ARM_REG_R0)


def verify(blob):
    if hashlib.sha256(blob).hexdigest() != SHA:
        raise ValueError(
            "expected the shared AirPods Pro 3 / Max 2 / AirPods 5 9B47 ACIB"
        )
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0, 0x110000)
    uc.mem_write(0, blob)
    uc.mem_map(RAM, 0x1000)

    # Uplink runs up to its first hardware-dependent call. The descriptor
    # length is separately visible at 0x984d6 in the static code.
    words = (0, 0x8000, 0xFFFFFFFF, 0xAF440D26, 0x2EF28235)
    uc.mem_write(RAM, struct.pack("<I", RAM + 0x100))
    uc.mem_write(RAM + 0x100, struct.pack("<I", RAM + 0x200))
    for word in words:
        uc.mem_write(RAM + 0x300, struct.pack("<I", word))
        run(uc, 0x98498, RAM, RAM + 0x300, 0, stop=0x984C0)
        prefix = b"\xaa\xaa" if word & 0x8000 else b"\x55\x55"
        if uc.mem_read(RAM + 0xC, 6) != prefix + struct.pack("<I", word):
            raise RuntimeError(f"uplink mismatch for word {word:#x}")

    rng = random.Random(9)
    for case in range(256):
        header, context = rng.randbytes(17), rng.randbytes(8)
        counter, subslot = rng.getrandbits(28), rng.getrandbits(6)
        part = case % 8
        uc.mem_write(RAM + 0x100, header)
        uc.mem_write(RAM + 0x200, context)
        params = struct.pack("<IIIB", RAM + 0x100, RAM + 0x200, counter, subslot)
        uc.mem_write(RAM, params)
        if part:
            run(uc, 0x9A37C, RAM, RAM + 0x300, part - 1)
        else:
            run(uc, 0x9A30C, RAM, RAM + 0x300)
        expected = build_auxiliary_block(
            header, counter=counter, subslot=subslot, context_8=context, part=part
        )
        if uc.mem_read(RAM + 0x300, 32) != expected:
            raise RuntimeError(f"authentication DMA mismatch in case {case}")

        address, clock = rng.randbytes(6), rng.getrandbits(26)
        uc.mem_write(RAM + 0x100, address)
        state = seed_hop_matrix(address, clock)
        warmup = advance_hop_prng(state)
        result = run(uc, 0x9BD78, RAM, RAM + 0x100, clock)
        if result != warmup or uc.mem_read(RAM, 20) != struct.pack("<5I", *state):
            raise RuntimeError(f"hop seed/warm-up mismatch in case {case}")
        for _ in range(4):
            result = run(uc, 0x777E0, RAM)
            expected_draw = advance_hop_prng(state)
            if result != expected_draw or uc.mem_read(RAM, 20) != struct.pack(
                "<5I", *state
            ):
                raise RuntimeError(f"hop draw mismatch in case {case}")
    print("5 uplink templates, 256 auxiliary blocks and 1280 hop PRNG draws matched")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acib", type=Path)
    args = parser.parse_args()
    verify(args.acib.read_bytes())


if __name__ == "__main__":
    main()

"""Verify the two Classic State-0 source templates and default duration in 24M372."""

import argparse
import hashlib
import random
import struct
import sys
from pathlib import Path

from classic_downlink import build_dma_header
from fetch_vision_acib import SHA
from replay_sink import RAM, run
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB, Uc
from unicorn.arm_const import (
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_R5,
    UC_ARM_REG_R6,
    UC_ARM_REG_R8,
    UC_ARM_REG_SP,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openulla_path import openulla_path  # noqa: E402

sys.path.insert(0, openulla_path("tools"))
from vision_classic_baseband import (
    build_auxiliary_block,
    first_descriptor_template,
    state0_duration_units,
)


def verify(blob):
    if hashlib.sha256(blob).hexdigest() != SHA:
        raise ValueError("expected Vision Pro M5 24M372 ACIB")
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0, 0x110000)
    uc.mem_write(0, blob)
    uc.mem_map(0x10027000, 0x1000)
    uc.mem_map(RAM, 0x1000)
    # Return from initializer/descriptor helpers that require broader controller state.
    for offset in (0x77C40, 0x97B40, 0x953BC):
        uc.mem_write(offset, b"\x70\x47")
    run(uc, 0x989E8)
    uc.mem_write(RAM, struct.pack("<II", RAM + 4, RAM + 8))
    values = []
    uc.hook_add(
        UC_HOOK_CODE,
        lambda core, *_: values.append(core.reg_read(UC_ARM_REG_R1)),
        begin=0x97BE0,
        end=0x97BE0,
    )
    for selector in (9, 10):
        run(uc, 0x98AE4, RAM, selector, 0, stop=0x98B3A)
        (buffer,) = struct.unpack("<I", uc.mem_read(uc.reg_read(UC_ARM_REG_SP), 4))
        bits = uc.reg_read(UC_ARM_REG_R2)
        if bits % 8 or uc.mem_read(buffer, bits // 8) != first_descriptor_template(
            selector
        ):
            raise RuntimeError(f"source template mismatch for selector {selector}")
        uc.emu_start(0x98B3B, 0x98B3E, count=256)
        descriptor = struct.unpack("<3I", uc.mem_read(RAM + 8 + 0x44, 12))
        dma_address = (buffer & 0x3FFFF) | (0x14A6 << 18)
        if descriptor != ((0x020F0001 | (bits << 1)), dma_address, 0x20):
            raise RuntimeError(
                f"source preamble descriptor mismatch for selector {selector}"
            )
        for size, bitmap in ((0, 0), (240, 3)):
            uc.reg_write(UC_ARM_REG_R3, 0)
            duration = run(uc, 0x99300, selector, size, bitmap.bit_count())
            units = values.pop()

            if (units, duration) != state0_duration_units(selector, size, bitmap):
                raise RuntimeError(
                    f"source duration mismatch for selector {selector}, size {size}"
                )
            print(
                f"selector {selector}, {size} bytes per plane: {units} units, {duration} us"
            )

    verify_headers(uc)


def verify_headers(uc):
    rng = random.Random(372)
    config, device, address, dest = [
        RAM + offset for offset in (0x100, 0x200, 0x300, 0x400)
    ]
    uc.mem_write(device + 0xC, struct.pack("<I", address))
    for case in range(256):
        source = rng.randbytes(6)
        initial = rng.randbytes(17)
        length = rng.getrandbits(12)
        options = rng.randbytes(10)
        mode = (case // 2) % 2
        divisor = (60, 80)[case % 2]
        control = bytearray(0x38)
        struct.pack_into("<I", control, 0, device)
        control[0xC:0xE] = options[8:]
        struct.pack_into("<I", control, 0x10, length)
        control[0x14:0x1C] = options[:8]
        struct.pack_into("<I", control, 0x34, dest)
        uc.mem_write(config, bytes(control))
        uc.mem_write(address, source)
        uc.mem_write(dest, initial)
        for register, value in {
            UC_ARM_REG_R4: config,
            UC_ARM_REG_R5: 0x10027B98,
            UC_ARM_REG_R6: divisor,
            UC_ARM_REG_R8: mode,
        }.items():
            uc.reg_write(register, value)
        run(uc, 0x98C68, 0, stop=0x98DA2)
        expected = build_dma_header(source, length, options, mode, divisor, initial)
        if uc.mem_read(dest, 17) != expected:
            raise RuntimeError(f"source header mismatch in case {case}")
        context_offset = RAM + 0x500
        output = RAM + 0x600
        counter, subslot, part = rng.getrandbits(28), rng.getrandbits(6), case % 8
        context = rng.randbytes(8)
        uc.mem_write(context_offset, context)
        uc.mem_write(
            device, struct.pack("<IIIB", dest, context_offset, counter, subslot)
        )
        if part:
            run(uc, 0x99FB0, device, output, part - 1)
        else:
            run(uc, 0x99F40, device, output)
        auxiliary = build_auxiliary_block(
            expected, counter=counter, subslot=subslot, part=part, context_8=context
        )
        if uc.mem_read(output, 32) != auxiliary:
            raise RuntimeError(f"source auxiliary block mismatch in case {case}")
        # Restore a pointer in the reused device record.
        uc.mem_write(device + 0xC, struct.pack("<I", address))
    print("256 complete 17-byte downlink DMA headers and 256 auxiliary blocks matched")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acib", type=Path)
    args = parser.parse_args()
    verify(args.acib.read_bytes())


if __name__ == "__main__":
    main()

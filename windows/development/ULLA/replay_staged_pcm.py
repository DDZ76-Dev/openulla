"""Replay staged PCM through stock AirPods Pro 3 receive firmware, offline."""

import argparse
import hashlib
import json
import os
import struct
import sys
import wave
from pathlib import Path

from stage_pcm import COMPANION
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn import arm64_const as a

PRO3_SBD1 = "c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf"
CONTEXT, QUEUE, RECORD, SCRATCH, OUT, STATUS, SETTINGS, STACK, STOP = (
    0x3000000 + index * 0x1000 for index in range(9)
)
BLOCK_FRAMES = 60
CLOCK_MASK = (1 << 26) - 1


class Pro3Channel:
    def __init__(self, firmware, side):
        self.core = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.core.mem_map(0, (len(firmware) + 4095) & ~4095)
        self.core.mem_write(0, firmware)
        self.core.mem_map(CONTEXT, 0x9000)
        self.side = side
        for offset, value in {
            0x23C: 3,
            0x240: 3,
            0x244: 10,
            0x24C: BLOCK_FRAMES,
            0x250: 1,
            0x268: 240,
            0x284: 1,
            0x2BC: 0x11,
            0x2C4: 15,
        }.items():
            self.word(CONTEXT + offset, value)
        self.core.mem_write(CONTEXT + 0x270, struct.pack("<Q", QUEUE))
        self.core.mem_write(QUEUE, struct.pack("<Q", RECORD))
        self.word(SETTINGS, side << 28)
        self.core.reg_write(a.UC_ARM64_REG_X2, SETTINGS)
        self.core.reg_write(a.UC_ARM64_REG_X19, CONTEXT)
        self.core.emu_start(0xA1114, 0xA1144, count=30)

    def word(self, address, value):
        self.core.mem_write(address, struct.pack("<I", value))

    def verify(self, index, record, pcm):
        self.word(CONTEXT + 0x278, index + 1)
        self.core.mem_write(RECORD, record)
        self.core.mem_write(OUT, bytes([0xFF]) * 240)
        for register, value in {
            a.UC_ARM64_REG_X0: CONTEXT,
            a.UC_ARM64_REG_X1: OUT,
            a.UC_ARM64_REG_X3: SCRATCH,
            a.UC_ARM64_REG_X4: STATUS,
            a.UC_ARM64_REG_SP: STACK + 0xF00,
            a.UC_ARM64_REG_X30: STOP,
        }.items():
            self.core.reg_write(register, value)
        self.core.emu_start(0xA186C, STOP, count=10000)
        expected = struct.pack("<60f", *(v / 32768 for v in pcm[self.side :: 2]))
        (clock,) = struct.unpack("<I", self.core.mem_read(CONTEXT + 0x258, 4))
        if (
            self.core.reg_read(a.UC_ARM64_REG_PC) != STOP
            or clock != (index + 1) & CLOCK_MASK
            or self.core.mem_read(OUT, 240) != expected
        ):
            raise ValueError(
                f"Pro 3 DSP mismatch at block {index}, channel {self.side}"
            )


def replay(wav, staging, fixtures, sbd1):
    firmware = sbd1.read_bytes()
    if hashlib.sha256(firmware).hexdigest() != PRO3_SBD1:
        raise ValueError("expected stock AirPods Pro 3 9B47 SBD1")
    os.environ["ULLA_APPLE_FW_DIR"] = str(fixtures.resolve())
    sys.path.insert(0, str(COMPANION / "stage2-protocol"))
    from media_stream import PERIOD, MediaFrame
    from verify import present_to_dsp

    from firmware import Bench

    acib = Bench("9B47")
    channels = [Pro3Channel(firmware, side) for side in range(2)]
    with (
        wave.open(str(wav), "rb") as source,
        (staging / "media-candidates.bin").open("rb") as staged,
    ):
        if source.getparams()[:3] != (2, 2, 48000) or source.getcomptype() != "NONE":
            raise ValueError("expected an uncompressed 48 kHz stereo S16LE WAV")
        frames = source.getnframes()
        if not frames or source.getnframes() * 4 > ((1 << 26) - 1) * 240:
            raise ValueError("empty WAV or clip too long for this replay")
        blocks = (frames + BLOCK_FRAMES - 1) // BLOCK_FRAMES
        for index in range(blocks):
            requested = min(frames - index * BLOCK_FRAMES, BLOCK_FRAMES) * 4
            expected = source.readframes(requested // 4)
            candidate = staged.read(497)
            if len(candidate) != 497 or len(expected) != requested:
                raise ValueError("truncated media candidate or WAV")
            frame = MediaFrame(index, index * PERIOD, candidate, b"", b"")
            # This injects the controller's two-plane completion. No RF is executed.
            record = present_to_dsp(acib, frame)
            pcm = struct.unpack("<120h", expected.ljust(240, b"\x00"))
            for channel in channels:
                channel.verify(index, record, pcm)
        if staged.read(1):
            raise ValueError("staged file extends beyond WAV")
    return {
        "frames": frames,
        "blocks": blocks,
        "compared_samples": 2 * frames,
        "compared_padded_samples": 2 * (blocks * BLOCK_FRAMES - frames),
        "completion": "synthetic, below the RF boundary",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path)
    parser.add_argument("staging", type=Path)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("sbd1", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.wav, args.staging, args.fixtures, args.sbd1)))


if __name__ == "__main__":
    main()

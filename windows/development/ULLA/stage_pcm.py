"""Stage a Windows PCM WAV at the Classic source controller boundary."""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

from classic_downlink import build_dma_header

COMPANION = (
    Path(__file__).resolve().parents[2] / "repos/airpods5-ulla-research/post74-radio"
)
SLOT_BYTES = 240


def validate_banks(destination, manifest, address):
    frames_left = manifest["frames"]
    expected_header = build_dma_header(address, SLOT_BYTES, b"\x03" + bytes(9), 0, 60)
    reconstructed = hashlib.sha256()
    with (
        (destination / "bank0.bin").open("rb") as even,
        (destination / "bank1.bin").open("rb") as odd,
        (destination / "media-candidates.bin").open("rb") as candidate,
    ):
        for _ in range(manifest["blocks"]):
            first, second = even.read(SLOT_BYTES), odd.read(SLOT_BYTES)
            if len(first) != SLOT_BYTES or len(second) != SLOT_BYTES:
                raise ValueError("truncated source bank")
            if (
                candidate.read(len(expected_header) + 2 * SLOT_BYTES)
                != expected_header + first + second
            ):
                raise ValueError(
                    "source header or media layout differs from the 24M372 fixture"
                )
            pcm = []
            for pair0, pair1 in zip(
                struct.iter_unpack("<ii", first),
                struct.iter_unpack("<ii", second),
                strict=True,
            ):
                pcm.extend((*pair0, *pair1))
            if any(not -524288 <= value < 524288 or value % 16 for value in pcm):
                raise ValueError(
                    "source bank contains values outside the signed 16-to-20-bit mapping"
                )
            frames = min(frames_left, 60)
            if any(pcm[2 * frames :]):
                raise ValueError("nonzero tail after the last WAV frame")
            reconstructed.update(
                struct.pack(f"<{2 * frames}h", *(v // 16 for v in pcm[: 2 * frames]))
            )
            frames_left -= frames
        if frames_left or any(stream.read(1) for stream in (even, odd, candidate)):
            raise ValueError("source bank length differs from the frame manifest")
    if reconstructed.hexdigest() != manifest["source_sha256"]:
        raise ValueError("source banks failed bit-exact WAV reconstruction")
    return reconstructed.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "wav", type=Path, help="uncompressed stereo S16LE WAV at 48 kHz"
    )
    parser.add_argument(
        "output", type=Path, help="new directory for controller fixtures"
    )
    parser.add_argument(
        "--source-le",
        type=bytes.fromhex,
        default=bytes(6),
        help="six source address bytes in controller memory order",
    )
    args = parser.parse_args()
    sys.path.insert(0, str(COMPANION / "active5"))
    from media import convert

    manifest = convert(args.wav, args.output, args.source_le)
    digest = validate_banks(args.output, manifest, args.source_le)
    print(
        json.dumps(
            {
                "verified_pcm_frames": manifest["frames"],
                "controller_blocks": manifest["blocks"],
                "pcm_sha256": digest,
                "evidence": "offline controller staging",
            }
        )
    )


if __name__ == "__main__":
    main()

"""Generate or analyze offline IQ for candidate HDR4/HDR8 profiles."""

import argparse
import json
from dataclasses import asdict
from itertools import permutations, product
from pathlib import Path

import numpy as np
from framing import decode_fixture, encode_fixture
from rf import EDR_MAPPING, Profile, detect_bursts, modulate, search

FIXTURE_SYNC = bytes.fromhex("dd670b59d4a1c5a330db1943cf")


def load_iq(path, encoding):
    if encoding == "npy":
        return np.load(path, mmap_mode="r", allow_pickle=False)
    if encoding == "cf32":
        if path.stat().st_size % 8:
            raise ValueError("raw cf32 IQ must contain complete I/Q pairs")
        return np.fromfile(path, dtype="<c8")
    dtype, divisor, center = {
        "sc16": ("<i2", 32768, 0),
        "cs8": ("i1", 128, 0),
        "cu8": ("u1", 128, 127.5),
    }[encoding]
    values = np.fromfile(path, dtype=dtype)
    if path.stat().st_size != values.size * values.itemsize or len(values) % 2:
        raise ValueError("raw IQ must contain complete I/Q pairs")
    pairs = (values.astype(np.float32) - center) / divisor
    return pairs.view(np.complex64)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    generate = subcommands.add_parser("generate")
    analyze = subcommands.add_parser("analyze")
    for subcommand in (generate, analyze):
        subcommand.add_argument("iq", type=Path)
        subcommand.add_argument("--sample-rate", type=int, default=20_000_000)
        subcommand.add_argument("--sync", type=bytes.fromhex)
        subcommand.add_argument(
            "--fixture-seed",
            type=lambda value: int(value, 0),
            help="enable the synthetic CRC/whitening frame",
        )
    generate.add_argument("--encoding", choices=("npy", "cf32"), default="npy")
    generate.add_argument("--rate", type=int, choices=(4, 8), default=8)
    generate.add_argument("--payload", type=bytes.fromhex, required=True)
    generate.add_argument("--bit-order", choices=("big", "little"), default="big")
    generate.add_argument("--offset-hz", type=float, default=0)
    analyze.add_argument(
        "--encoding", choices=("npy", "cf32", "sc16", "cs8", "cu8"), default="npy"
    )
    analyze.add_argument("--rate", choices=("4", "8", "both"), default="both")
    analyze.add_argument(
        "--payload-bytes", type=int, help="bytes excluding sync and fixture overhead"
    )
    analyze.add_argument(
        "--bit-order", choices=("big", "little", "both"), default="both"
    )
    analyze.add_argument("--all-mappings", action="store_true")
    analyze.add_argument("--max-cfo", type=float, default=100_000)
    analyze.add_argument("--min-sync", type=float, default=0.8)
    analyze.add_argument("--power-threshold", type=float)
    analyze.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    sync = args.sync if args.sync is not None else FIXTURE_SYNC
    framed = args.fixture_seed is not None
    try:
        if args.command == "generate":
            frame = (
                encode_fixture(args.payload, args.fixture_seed)
                if framed
                else args.payload
            )
            wave = modulate(
                sync + frame, Profile(args.rate, args.bit_order), args.sample_rate
            )
            wave *= np.exp(
                2j * np.pi * args.offset_hz / args.sample_rate * np.arange(len(wave))
            )
            wave = np.pad(wave, (269, 1024))
            with args.iq.open("wb") as output:
                if args.encoding == "cf32":
                    wave.astype("<c8").tofile(output)
                else:
                    np.save(output, wave, allow_pickle=False)
            return
        iq = load_iq(args.iq, args.encoding)
        if args.payload_bytes is None:
            print(
                json.dumps(
                    {
                        "bursts": detect_bursts(
                            iq, block=32, power_threshold=args.power_threshold
                        )
                    }
                )
            )
            return
        if args.payload_bytes < 0:
            raise ValueError("payload length must be nonnegative")
        rates = (4, 8) if args.rate == "both" else (int(args.rate),)
        orders = ("big", "little") if args.bit_order == "both" else (args.bit_order,)
        mappings = permutations(range(4)) if args.all_mappings else (EDR_MAPPING,)
        profiles = [Profile(*values) for values in product(rates, orders, mappings)]
        candidates = search(
            iq,
            args.sample_rate,
            sync,
            args.payload_bytes + 4 * framed,
            profiles,
            workers=args.workers,
            min_sync=args.min_sync,
            max_cfo=args.max_cfo,
            power_threshold=args.power_threshold,
        )
        report = []
        for candidate in candidates:
            row = asdict(candidate)
            row["payload"] = candidate.payload.hex()
            if framed:
                try:
                    row["fixture_payload"] = decode_fixture(
                        candidate.payload, args.fixture_seed
                    ).hex()
                except ValueError as error:
                    row["fixture_error"] = str(error)
            report.append(row)
        print(json.dumps(report, indent=2))
    except (ValueError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

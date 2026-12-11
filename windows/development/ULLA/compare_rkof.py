"""Locate relocated RKOF session tables by matching the reference state/event graph."""

import argparse
import json
import re
import struct
from pathlib import Path

REFERENCE_INDEX = 0x1BE53C
INDEX = struct.Struct("<II")
ROW = struct.Struct("<IIII")


def read_table(image, offset):
    states = []
    for index in range(16):
        pointer, count = INDEX.unpack_from(image, offset + index * INDEX.size)
        if (pointer == 0) != (count == 0) or pointer % 4 or count > 64:
            raise ValueError("invalid state index entry")
        if pointer + count * ROW.size > len(image):
            raise ValueError("state rows outside RKOF")
        rows = [
            ROW.unpack_from(image, pointer + item * ROW.size) for item in range(count)
        ]
        if any(not handler & 1 or handler >= len(image) for *_, handler in rows):
            raise ValueError("invalid Thumb handler")
        states.append(rows)
    return states


def graph(table):
    return [[row[:3] for row in rows] for rows in table]


def locate(image, reference):
    pattern = b"".join(
        b".{4}" + re.escape(struct.pack("<I", len(rows))) for rows in reference
    )
    matches = []
    for match in re.finditer(pattern, image, flags=re.DOTALL):
        offset = match.start()
        if offset % 4:
            continue
        try:
            table = read_table(image, offset)
        except ValueError:
            continue
        if graph(table) == graph(reference):
            matches.append((offset, table))
    if len(matches) != 1:
        raise ValueError(
            f"expected one matching state/event graph, found {len(matches)}"
        )
    return matches[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "reference", type=Path, help="AirPods Pro 2 USB-C build 9A348 RKOF"
    )
    parser.add_argument("targets", type=Path, nargs="+")
    args = parser.parse_args()
    reference = read_table(args.reference.read_bytes(), REFERENCE_INDEX)
    report = []
    for target in args.targets:
        offset, states = locate(target.read_bytes(), reference)
        report.append(
            {
                "file": str(target),
                "table_offset": hex(offset),
                "states": [
                    [
                        {
                            "event": event,
                            "ok": ok,
                            "other": other,
                            "handler": hex(handler & ~1),
                        }
                        for event, ok, other, handler in rows
                    ]
                    for rows in states
                ],
            }
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

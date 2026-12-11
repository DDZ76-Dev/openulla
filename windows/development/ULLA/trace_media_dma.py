"""Trace Classic media bytes and lengths up to the Vision Pro ACIB doorbell."""

import argparse
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

from trace_phy_config import REPLAY
from unicorn import UC_HOOK_MEM_READ

MEDIA = (0x52982000, 0x52982400)


def trace(firmware, selector, length, fill, addresses):
    reads = []

    class MediaBench(firmware.Bench):
        def call(self, address, *args):
            if address != 0x98BDC:
                return super().call(address, *args)
            self.cpu.mem_map(MEDIA[0], 0x1000)
            for index, bus_address in enumerate(addresses):
                cpu_address = 0x10000000 | (bus_address & 0x3FFFF)
                payload = bytes([fill ^ (0xFF * index)]) * length
                for alias in (bus_address, cpu_address):
                    self.cpu.mem_write(alias, payload)
                    self.cpu.hook_add(
                        UC_HOOK_MEM_READ,
                        lambda _, __, read_address, *rest: reads.append(read_address),
                        begin=alias,
                        end=alias + len(payload) - 1,
                    )
                self.put(args[1] + 0x24 + 4 * index, bus_address)
            return super().call(address, *args)

    with patch.object(firmware, "Bench", MediaBench):
        tx = firmware.source(selector, firmware.WORDS[0], 3, length)
    tasks = [
        row
        for row in tx["mmio"]
        if row["stage"] == "header and segments" and "words_00_to_68" in row
    ]
    if reads:
        raise ValueError("ACIB CPU accessed the media payload")
    media_tasks = [
        (row, [int(word, 16) for word in row["words_00_to_68"]]) for row in tasks
    ]
    media = []
    for pointer in addresses:
        [(row, words)] = [(row, w) for row, w in media_tasks if w[18] == pointer]
        if words[17] != (0x020F0001 | (length << 4)) or words[19] != 0x20:
            raise ValueError(f"unexpected payload length control: {words[17]:#x}")
        media.append(
            {
                "doorbell_pc": row["pc"],
                "task_address": row["value"],
                "control": hex(words[17]),
                "payload_address": hex(words[18]),
                "following_word": hex(words[19]),
            }
        )
    return tx, media


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path, help="companion ULLA_APPLE_FW_DIR")
    args = parser.parse_args()
    os.environ["ULLA_APPLE_FW_DIR"] = str(args.fixtures.resolve())
    sys.path.insert(0, str(REPLAY))
    import firmware

    report = {}
    alternate = tuple(address + 0x100 for address in MEDIA)
    old_address = {hex(new): hex(old) for new, old in zip(alternate, MEDIA)}
    for selector in (9, 10):
        report[selector] = {}
        for length in (16, 17, 32, 240):
            baseline, tasks = trace(firmware, selector, length, 0, MEDIA)
            changed, _ = trace(firmware, selector, length, 0xA6, MEDIA)
            relocated, relocated_tasks = trace(
                firmware, selector, length, 0xA6, alternate
            )
            if baseline != changed:
                raise ValueError("media contents changed the firmware trace")
            for row in relocated["mmio"]:
                words = row.get("words_00_to_68")
                if words and words[18] in old_address:
                    words[18] = old_address[words[18]]
            if baseline != relocated:
                raise ValueError(
                    "media address move affected fields beyond the pointers"
                )
            report[selector][length] = {
                "tasks": tasks,
                "relocated_tasks": relocated_tasks,
            }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

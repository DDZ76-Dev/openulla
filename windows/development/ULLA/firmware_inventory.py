"""Inventory Apple UARP packages using OpenULLA's container readers."""

import argparse
import hashlib
import json
import plistlib
import re
import sys
from collections import Counter
from pathlib import Path
from struct import unpack_from
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from openulla_path import openulla_path

sys.path.insert(0, openulla_path("tools", prefer="openulla-original"))
import ftab
import uarp


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inventory(archive, destination):
    with ZipFile(archive) as package:
        bad_member = package.testzip()
        if bad_member:
            raise ValueError(f"{archive}: bad ZIP CRC for {bad_member}")
        members = [
            name for name in package.namelist() if name.endswith("/firmware.uarp")
        ]
        if len(members) != 1:
            raise ValueError(f"{archive}: expected one firmware.uarp, got {members}")
        image = package.read(members[0])
        version = plistlib.loads(package.read("version.plist"))
    header, payloads = uarp.payloads(image)
    if not 44 <= header["total"] <= len(image):
        raise ValueError(f"{archive}: SuperBinary length mismatch")

    destination.mkdir(parents=True, exist_ok=True)
    (destination / "firmware.uarp").write_bytes(image)
    records = {}

    def visit(parent, base, table, entries):
        seen = Counter()
        for tag, offset, size in entries:
            seen[tag] += 1
            if not re.fullmatch(r"[a-zA-Z0-9_ -]{4}", tag):
                raise ValueError(f"invalid tag {tag!r}")
            if offset < 0 or size < 0 or offset + size > len(table):
                raise ValueError(f"{tag} is outside {parent or 'UARP'}")
            name = tag if seen[tag] == 1 else f"{tag}#{seen[tag]}"
            key = f"{parent}/{name}" if parent else name
            data = table[offset : offset + size]
            path = destination / (key + ".bin")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            markers = {}
            for match in re.finditer(rb"(?:\A|\x00)([\x20-\x7e]{5,})(?=\x00)", data):
                value = match[1]
                if b"ulla" in value.lower():
                    markers.setdefault(value.decode("ascii"), []).append(match.start(1))
            records[key] = {
                "uarp_offset": base + offset,
                "bytes": size,
                "sha256": sha(data),
                "ulla_strings": markers,
            }
            if data[0x20:0x28] == ftab.MAGIC:
                (count,) = unpack_from("<I", data, 0x28)
                end = 0x30 + count * 16
                entries = ftab.entries(data[:end])
                if end > len(data) or len(entries) != count:
                    raise ValueError(f"{key}: invalid FTAB entry count {count}")
                visit(key, base + offset, data, entries)

    visit(
        "",
        0,
        image[: header["total"]],
        [(p["tag"], p["offset"], p["length"]) for p in payloads],
    )
    return {
        "zip_sha256": sha(archive.read_bytes()),
        "uarp_sha256": sha(image),
        "uarp_header": header,
        "trailer_bytes": len(image) - header["total"],
        "version_plist": version,
        "payloads": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("archives", nargs="*", type=Path)
    args = parser.parse_args()
    archives = args.archives or sorted((ROOT / "firmware").glob("*.zip"))
    if not archives or len({path.stem.casefold() for path in archives}) != len(
        archives
    ):
        parser.error("supply ZIP archives with distinct filenames")
    report = {path.stem: inventory(path, args.output / path.stem) for path in archives}
    (args.output / "inventory.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for name, asset in report.items():
        print(
            f"{name}: {len(asset['payloads'])} payloads, UARP SHA-256 {asset['uarp_sha256']}"
        )


if __name__ == "__main__":
    main()

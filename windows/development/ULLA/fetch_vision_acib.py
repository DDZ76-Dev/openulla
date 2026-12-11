"""Fetch one FTAB from Apple's Vision Pro IPSW using HTTP ranges."""

import argparse
import hashlib
import io
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from firmware_inventory import ftab

URL = (
    "https://updates.cdn-apple.com/2026FallFCS/f07f1823-ed20-434c-b3a5-035e03e17e3a/"
    "Apple_Vision_Pro_M5_27.0.1_24M372_Restore.ipsw"
)
MEMBER = "Firmware/n301aw3btulla/ftab.bin"
SHA = "32373dd3e5984f218d1da537d4a43413853fc00f7782eb48aee34bc8c18a8b9d"
COMPONENTS = {
    "acib": SHA,
    "phyb": "1aa3982191a8f27c2272a11f1cbd358f9d589185fe7960418f7fe0720e89c7ad",
    "rkos": "7e756884c523a827887cbd1251488a1255e04181ff2d9d1b0cc4cb1a775e2a0f",
}


class RangeFile(io.RawIOBase):
    def __init__(self, url):
        self.url = url
        self.position = 0
        self.tail, self.size = self.request("-65536")

    def request(self, bounds):
        request = Request(self.url, headers={"Range": f"bytes={bounds}"})
        with urlopen(request, timeout=30) as response:
            if response.status != 206:
                raise OSError("the server must support byte ranges")
            interval, total = (
                response.headers["Content-Range"].removeprefix("bytes ").split("/")
            )
            start, end = map(int, interval.split("-"))
            total = int(total)
            expected = (
                (max(0, total - int(bounds[1:])), total - 1)
                if bounds.startswith("-")
                else (tuple(map(int, bounds.split("-"))))
            )
            if (start, end) != expected or end - start >= 32 << 20:
                raise OSError("unexpected or oversized byte range")
            size = end - start + 1
            data = response.read(size + 1)
            if len(data) != size:
                raise OSError("truncated range")
            return data, total

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[
            whence
        ]
        if base + offset < 0:
            raise OSError("negative position")
        self.position = base + offset
        return self.position

    def read(self, size=-1):
        start = self.position
        end = self.size if size < 0 else min(self.size, start + size)
        if start >= end:
            return b""
        tail_start = self.size - len(self.tail)
        if start >= tail_start:
            data = self.tail[start - tail_start : end - tail_start]
        else:
            data, total = self.request(f"{start}-{end - 1}")
            if total != self.size:
                raise OSError("archive length changed")
        self.position = end
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--component", choices=COMPONENTS, default="acib")
    args = parser.parse_args()
    with RangeFile(URL) as stream, ZipFile(stream) as archive:
        table = archive.read(MEMBER)
    offset, size = next(
        (offset, size)
        for tag, offset, size in ftab.entries(table)
        if tag == args.component
    )
    image = table[offset : offset + size]
    digest = hashlib.sha256(image).hexdigest()
    if digest != COMPONENTS[args.component]:
        raise ValueError(f"24M372 {args.component} hash mismatch: {digest}")
    args.output.write_bytes(image)
    print(f"{MEMBER} {args.component} at {offset:#x}, {size} bytes, SHA-256 {digest}")


if __name__ == "__main__":
    main()

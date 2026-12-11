"""Check the Classic source DMA header's byte layout without loading firmware."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "development/ULLA"))
from classic_downlink import build_dma_header


def test_source_header_known_zero_and_two_plane_cases():
    address = bytes.fromhex("665544332211")
    assert build_dma_header(address, 0, bytes(10), 0, 60).hex() == (
        "0000000066554433000000000004000000"
    )
    assert build_dma_header(address, 240, b"\x03" + bytes(9), 0, 60).hex() == (
        "1402000066554433f03000000004000000"
    )

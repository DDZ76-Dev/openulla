"""The UHI model reproduces the header arithmetic recovered from libULLAConcierge."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("uhi_model", ROOT / "development/ULLA/uhi_model.py")
uhi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uhi)


def test_header_fields_round_trip():
    word = uhi.header(0x3A5, 0x9)
    assert word == 0x3A5 | (9 << 10) | 0x4000
    assert uhi.parse_header(word) == {"oid": 0x3A5, "gid": 9, "fixed": True, "multipart": 0}
    assert uhi.parse_header(uhi.header(1, 2, multipart=True))["multipart"] == 1


def test_multipart_split_at_45_bytes_into_44_byte_parts():
    assert len(uhi.frame_command(1, 1, bytes(44))) == 1
    parts = uhi.frame_command(1, 1, bytes(100))
    assert [len(p) - 4 for p in parts] == [44, 44, 12]
    with pytest.raises(ValueError):
        uhi.frame_command(1, 1, bytes(0x555))


def test_start_5g_scan_layout():
    key = bytes(range(16))
    msg = uhi.Start5GScan(bytes(6), 0x0B, 1 << 2, key)
    body = msg.body()
    assert len(body) == 26 and body[:2] == b"\x25\x00"
    assert msg.frame()[:6] == bytes.fromhex("040004002500")
    back = uhi.Start5GScan.parse(body)
    assert back.key == key and back.band_bit == 4 and not back.key_is_stored_reference
    assert uhi.Start5GScan(bytes(6), 1, 1, bytes(16)).key_is_stored_reference
    assert len(uhi.create_5g_connection_payload(1, key, bytes(6))) == 24


def test_event_types_and_aacp_relay():
    assert uhi.event_type(0x81, 0x02) == 0x8102
    assert uhi.event_type(5, 3) == 0xFFF03
    assert uhi.event_type(0x12, 0x34) == 0xFFFFF
    relay = uhi.AacpRelay.parse(bytes.fromhex("0400") + bytes(6) + b"\x01")
    assert relay.opcode == 0x04 and relay.handled_by_bluetoothd
    assert len(uhi.ULLA_MANAGER) == 21 and uhi.ULLA_MANAGER[5] == "Stream Start Confirm"

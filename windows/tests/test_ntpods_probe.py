"""Offline checks of the NTPods proxy probe's AAP frame parsing (no hardware)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "ntpods_ulla_probe", ROOT / "development/ULLA/ntpods_ulla_probe.py"
)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_start_and_stop_encodings_match_measured_bytes():
    from openulla import aap

    assert aap.start_session(0) == bytes.fromhex("04000400360000")
    assert aap.stop_session() == bytes.fromhex("040004003c0000000000")


def test_status_reply_parses_by_opcode():
    opcode, body = probe.parse_frame(bytes.fromhex("040004003700761700 00".replace(" ", "")))
    assert opcode == 0x37
    assert probe.status_of(opcode, body) == 0x1776
    opcode, body = probe.parse_frame(bytes.fromhex("04000400370000000000"))
    assert probe.status_of(opcode, body) == 0


def test_non_status_frames_are_not_mistaken_for_status():
    battery = bytes.fromhex("040004000400030201640102016401")
    opcode, body = probe.parse_frame(battery)
    assert opcode == 0x04
    assert probe.status_of(opcode, body) is None
    # 0x37 with the wrong body length is not a status reply.
    assert probe.status_of(0x37, b"\0\0") is None
    # Handshake replies (frame type 1) are not data frames.
    assert probe.parse_frame(bytes.fromhex("01000400000001000300")) is None


def test_start5g_frame_layout_and_address_order():
    key = bytes(range(16))
    msg = probe.build_start5g("11:22:33:44:55:66", "msb", 0x07, 1, key=key)
    frame = msg.frame()
    assert frame[:6] == bytes.fromhex("040004002500")
    assert frame[6:12] == bytes.fromhex("112233445566")
    assert frame[12:14] == bytes([0x07, 0x02])
    assert frame[14:] == key and len(frame) == 30
    parsed = probe.parse_frame(frame)
    assert parsed[0] == 0x25 and len(parsed[1]) == 24
    lsb = probe.build_start5g("112233445566", "lsb", 0x07, 1, key=key)
    assert lsb.address == bytes.fromhex("665544332211")
    assert probe.build_start5g("zero", "msb", 1, 0).key != bytes(16)  # random key


def test_start5g_rejects_bad_fields():
    import pytest

    with pytest.raises(ValueError):
        probe.build_start5g("1122", "msb", 7, 1)
    with pytest.raises(ValueError):
        probe.build_start5g("zero", "msb", 7, 8)


def test_start5g_refuses_all_zero_key():
    import pytest

    with pytest.raises(ValueError):
        probe.build_start5g("zero", "msb", 7, 1, key=bytes(16))

"""Explicit sample framing for synthetic IQ fixtures and candidate CRC/whitening tests."""

from binascii import crc_hqx
from hmac import compare_digest


def whiten(data, seed, tap_mask=0x09):
    """Apply an LSB-first 7-bit additive LFSR with caller-supplied seed and taps."""
    if not 0 < seed < 128 or not 0 < tap_mask < 128 or not tap_mask & 1:
        raise ValueError(
            "seed and taps must be nonzero seven-bit values, with tap bit 0 set"
        )
    output = bytearray()
    for octet in data:
        mask = 0
        for index in range(8):
            mask |= (seed & 1) << index
            feedback = (seed & tap_mask).bit_count() & 1
            seed = (seed >> 1) | (feedback << 6)
        output.append(octet ^ mask)
    return bytes(output)


def encode_fixture(payload, seed):
    """An experiment frame using length LE16, payload and CRC-16/CCITT-FALSE BE16."""
    body = len(payload).to_bytes(2, "little") + payload
    return whiten(body + crc_hqx(body, 0xFFFF).to_bytes(2, "big"), seed)


def decode_fixture(frame, seed):
    raw = whiten(frame, seed)
    if len(raw) < 4 or int.from_bytes(raw[:2], "little") != len(raw) - 4:
        raise ValueError("fixture length mismatch")
    body, crc = raw[:-2], raw[-2:]
    if not compare_digest(crc_hqx(body, 0xFFFF).to_bytes(2, "big"), crc):
        raise ValueError("fixture CRC mismatch")
    return body[2:]

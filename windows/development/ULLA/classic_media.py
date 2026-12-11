"""Classic v1.1 type-3 local receive record used by the 9B47 SBD1 DSP."""

import struct

STEREO_PAIRS = 60
SAMPLES = 2 * STEREO_PAIRS
CLOCK_MASK = (1 << 26) - 1
HEADER = struct.Struct("<4I")


def build_type3_record(samples, clock, phase, *, unused_word=0):
    """Build a DSP fixture from interleaved signed 20-bit words and one active phase."""
    if len(samples) != SAMPLES or any(
        not -(1 << 19) <= value < 1 << 19 for value in samples
    ):
        raise ValueError("expected 60 stereo pairs of signed 20-bit samples")
    if phase not in (0, 1):
        raise ValueError("expected phase 0 or 1")
    lanes = [unused_word] * (2 * SAMPLES * (phase + 1))
    for channel in range(2):
        start = (2 * phase + channel) * SAMPLES
        lanes[start : start + SAMPLES : 2] = [
            value & 0xFFFFF for value in samples[channel::2]
        ]
    flags = 0xC if phase else 3
    return HEADER.pack((flags << 16) | 0x13, clock & CLOCK_MASK, 0, 0) + struct.pack(
        f"<{len(lanes)}I", *lanes
    )


def read_fixture_samples(record):
    """Read the single active phase from a record produced by build_type3_record."""
    if len(record) < HEADER.size:
        raise ValueError("truncated type-3 header")
    header, *_ = HEADER.unpack_from(record)
    if header not in (0x30013, 0xC0013):
        raise ValueError("expected a type-3 fixture with one stereo phase")
    phase = int(header == 0xC0013)
    if len(record) != HEADER.size + 8 * SAMPLES * (phase + 1):
        raise ValueError("unexpected type-3 fixture size")
    first_plane = HEADER.size + 8 * phase * SAMPLES
    planes = [
        struct.unpack_from(
            "<I", record, first_plane + channel * SAMPLES * 4 + index * 8
        )[0]
        for index in range(STEREO_PAIRS)
        for channel in range(2)
    ]
    return [((word & 0xFFFFF) ^ 0x80000) - 0x80000 for word in planes]

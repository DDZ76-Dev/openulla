"""Assemble the Classic State-0 source's 17-byte controller DMA header."""

import struct

HEADER = struct.Struct("<I4sIIB")


def build_dma_header(
    source_address,
    segment_length,
    stream_options,
    mode_bit,
    divisor,
    initial=bytes(HEADER.size),
):
    """Apply 24M372 ACIB 0x98c68..0x98da0 to a caller-supplied initial buffer.

    source_address uses controller memory order. stream_options are the eight
    consecutive bytes at config offsets +0x14 through +0x1b, then the two
    bytes at +0x0c and +0x0d. The option names and RF serialization are open.
    """
    if (
        len(source_address) != 6
        or len(stream_options) != 10
        or len(initial) != HEADER.size
    ):
        raise ValueError(
            "expected six address bytes, ten option bytes, and a 17-byte header"
        )
    if (
        not 0 <= segment_length <= 0xFFF
        or mode_bit not in (0, 1)
        or divisor not in (60, 80)
    ):
        raise ValueError("invalid segment length, mode bit or protection divisor")
    bitmap, a, b, c, d, e, f, g, h, j = stream_options
    work = (segment_length + 8) * bitmap.bit_count()
    protected = work + 4 * ((work + divisor - 1) // divisor)
    first, _, _, fourth, _ = HEADER.unpack(initial)
    first = (first & 0xFFFC0000) | (mode_bit << 17) | ((h & 1) << 16) | protected
    third = (
        segment_length
        | ((bitmap & 15) << 12)
        | ((a & 127) << 16)
        | ((j & 1) << 23)
        | ((b & 31) << 24)
        | ((c & 7) << 29)
    )
    fourth = (
        (fourth & ~0xF6F)
        | (d & 1)
        | ((e & 7) << 1)
        | ((f & 1) << 5)
        | ((g & 1) << 6)
        | 0x400
    )
    return HEADER.pack(first, source_address[:4], third, fourth, 0)

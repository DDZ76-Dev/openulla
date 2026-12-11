"""Test the local DSP fixture layout independently of Unicorn."""

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "development/ULLA"))
from classic_media import build_type3_record, read_fixture_samples


@pytest.mark.parametrize("phase", (0, 1))
def test_stereo_sample_lanes(phase):
    expected = [-524288, 524287, -1, 0, 1, -2] + list(range(114))
    record = build_type3_record(expected, 0x100, phase, unused_word=0xDEADBEEF)
    assert struct.unpack_from("<II", record) == ((3 << (16 + 2 * phase)) | 0x13, 0x100)
    offset = 16 + 960 * phase
    assert struct.unpack_from("<III", record, offset) == (0x80000, 0xDEADBEEF, 0xFFFFF)
    assert struct.unpack_from("<I", record, offset + 480) == (0x7FFFF,)
    assert read_fixture_samples(record) == expected
    with pytest.raises(ValueError, match="size"):
        read_fixture_samples(record[:-1])

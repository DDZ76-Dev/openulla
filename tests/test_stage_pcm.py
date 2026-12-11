"""The Windows WAV staging entry point reconstructs both banks bit-exactly."""

import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not (ROOT / "repos/airpods5-ulla-research/post74-radio").is_dir(),
    reason="needs Colorfulshadow/airpods5-ulla-research cloned into repos/",
)


def test_pcm_wav_stages_partial_final_block(tmp_path):
    wav = tmp_path / "input.wav"
    frames = b"\x00\x80\xff\x7f\xff\xff\x01\x00" * 30 + b"\x34\x12\xbc\xea"
    with wave.open(str(wav), "wb") as out:
        out.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
        out.writeframes(frames)
    out = tmp_path / "staged"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(ROOT / "development/ULLA/stage_pcm.py"),
            str(wav),
            str(out),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    record = json.loads(result.stdout)
    assert (record["verified_pcm_frames"], record["controller_blocks"]) == (61, 2)
    assert (
        (out / "bank0.bin").stat().st_size == (out / "bank1.bin").stat().st_size == 480
    )

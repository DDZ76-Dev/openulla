"""Independent phase/CRC vectors and noisy software IQ round trips."""

import os
import subprocess
import sys
from itertools import permutations
from pathlib import Path

import numpy as np
import pytest

SDR = Path(__file__).resolve().parents[1] / "development/SDR"
sys.path.insert(0, str(SDR))
from framing import decode_fixture, encode_fixture, whiten
from rf import Profile, detect_bursts, modulate, phase_increments, search

FS = 20_000_000
SYNC = bytes.fromhex("b293687231fa90dfaa91735e")


def test_phase_increments_and_fixture_vectors():
    np.testing.assert_allclose(
        np.angle(phase_increments(b"\x1b", Profile(4))),
        np.pi * np.array([1, 3, -1, -3]) / 4,
    )
    assert whiten(b"\0", 0x41) == b"\xc1"
    payload = bytes.fromhex("000102ff")
    assert encode_fixture(payload, 0x41).hex() == "c5ac9cb652826e65"
    corrupted = bytearray(encode_fixture(payload, 0x41))
    corrupted[3] ^= 0x80
    with pytest.raises(ValueError, match="CRC"):
        decode_fixture(bytes(corrupted), 0x41)


def test_blind_search_noisy_bursts_and_noise_only():
    expected = [
        (Profile(4, "little", (2, 0, 3, 1)), b"\x01\x02\xb5", -43_000),
        (Profile(8, "big"), b"\x90\x55\x21", 71_000),
    ]
    rng = np.random.default_rng(47)
    iq = (rng.normal(size=8192) + 1j * rng.normal(size=8192)) * 0.04
    clean_noise = iq.copy()
    for (profile, payload, cfo), start in zip(expected, (337, 4489)):
        wave = modulate(SYNC + payload, profile, FS)
        iq[start : start + len(wave)] += wave * np.exp(
            1j * (0.36 + 2 * np.pi * cfo / FS * np.arange(len(wave)))
        )
    profiles = [
        Profile(rate, order, mapping)
        for rate in (4, 8)
        for order in ("big", "little")
        for mapping in permutations(range(4))
    ]
    assert len(detect_bursts(iq, block=32)) == 2
    assert search(clean_noise, FS, SYNC, 3, profiles) == []
    candidates = search(iq, FS, SYNC, 3, profiles, workers=3)
    assert len(candidates) == 2
    for candidate, (profile, payload, cfo), start in zip(
        sorted(candidates, key=lambda candidate: candidate.reference_sample),
        expected,
        (337, 4489),
    ):
        assert candidate.profile == profile
        assert candidate.payload == payload
        assert candidate.frequency_offset_hz == pytest.approx(cfo, abs=600)
        assert candidate.reference_sample == pytest.approx(start, abs=5)


def test_cli_framed_round_trip(tmp_path):
    iq = tmp_path / "test.npy"
    cli = [sys.executable, str(SDR / "iq.py")]
    env = {**os.environ, "OPENBLAS_NUM_THREADS": "1"}
    subprocess.run(
        cli
        + [
            "generate",
            str(iq),
            "--rate",
            "4",
            "--payload",
            "0136",
            "--fixture-seed",
            "0x41",
        ],
        check=True,
        env=env,
    )
    result = subprocess.run(
        cli + ["analyze", str(iq), "--payload-bytes", "2", "--fixture-seed", "0x41"],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    assert '"fixture_payload": "0136"' in result.stdout

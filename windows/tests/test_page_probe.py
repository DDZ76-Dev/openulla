"""Access-code vectors (spec + ACIB emulation) and noisy page/reply round trips."""

import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "development/ULLA"))
import page_probe as pp

ASSETS = Path(os.environ.get("TEMP", "/tmp")) / "airpods-ulla-assets"
PRO3_ACIB = ASSETS / "AirPods-Pro-3-9B47/FTAB/acib.bin"
FS = 20_000_000
LAP = 0x5A1C3E  # arbitrary test LAP, not a real device


def test_known_sync_words():
    # LAP 0 gives the well-known default codeword (bit i = i-th bit on air).
    assert pp.sync_word(0) == 0xB0000002C7820E7E
    assert pp.sync_word(pp.GIAC) == 0x4E7A2CCE331A3AE2
    # Every sync word is a valid codeword: parity of the info part.
    for lap in (0, pp.GIAC, 0xFFFFFF, LAP):
        s = pp.sync_word(lap) ^ pp.PN
        assert pp._parity(s >> 34) == s & ((1 << 34) - 1)


def test_id_packet_layout():
    bits = pp.id_packet_bits(LAP)
    assert len(bits) == 68
    sync = pp.sync_word(LAP)
    assert bits[4:] == [sync >> i & 1 for i in range(64)]
    assert bits[3] != bits[4]  # preamble alternates into the sync word


@pytest.mark.skipif(not PRO3_ACIB.exists(), reason="9B47 ACIB not present")
def test_matches_acib_generator():
    gen = pp.FirmwareGenerator(PRO3_ACIB.read_bytes())
    rng = np.random.default_rng(5)
    laps = [0, pp.GIAC, 0xFFFFFF, 0x800000, *rng.integers(0, 1 << 24, 24)]
    for lap in laps:
        assert gen(int(lap)) == pp.sync_word(int(lap))


def _channel(signal, rng, snr_db, cfo_hz, delay):
    sig = np.concatenate([np.zeros(delay, np.complex64), signal])
    n = np.arange(len(sig))
    sig = sig * np.exp(2j * np.pi * cfo_hz * n / FS)
    noise_power = 10 ** (-snr_db / 10)
    noise = rng.normal(scale=np.sqrt(noise_power / 2), size=(len(sig), 2))
    return (sig + noise[:, 0] + 1j * noise[:, 1]).astype(np.complex64)


def test_page_train_and_reply_round_trip():
    rng = np.random.default_rng(11)
    window = pp.sweep_plan("unii1")[1]
    tx = pp.tx_buffer(LAP, window, FS)
    lower, _ = pp._band_of(window)
    sched = pp.train_schedule(window.channels)
    # The scanner answers the 5th ID of the train, one slot later, same channel.
    t_us, ch = sched[4]
    off = lower + ch - window.center_mhz
    reply_at = int(round((t_us + pp.SLOT_US) * 1e-6 * FS))
    burst = pp.gfsk(pp.id_packet_bits(LAP), FS)
    rx = np.zeros(len(tx) + len(burst), np.complex64)
    n = np.arange(len(burst))
    rx[reply_at : reply_at + len(burst)] = burst * np.exp(
        2j * np.pi * off * 1e6 * (reply_at + n) / FS
    )
    rx = _channel(rx, rng, snr_db=6, cfo_hz=40e3, delay=0)
    offsets = sorted({int(lower + c - window.center_mhz) for c in window.channels})
    hits = pp.detect_id(rx, FS, LAP, offsets)
    own = [int(round(t * 1e-6 * FS)) for t, _ in sched]
    found = pp.replies(hits, own, FS)
    assert [(h.channel_offset_mhz) for h in found] == [int(off)]
    assert abs(found[0].sample - reply_at) < FS // 1_000_000 * 3


def test_coherent_detector_at_0db_with_cfo():
    rng = np.random.default_rng(21)
    burst = pp.gfsk(pp.id_packet_bits(LAP), FS, h=0.30)
    found = 0
    for _ in range(10):
        sig = np.zeros(6000, np.complex64)
        cfo = rng.uniform(-100e3, 100e3)
        sig[2000 : 2000 + len(burst)] = burst * np.exp(
            2j * np.pi * cfo * np.arange(len(burst)) / FS
        )
        # 0 dB SNR in 1 MHz = noise power 20x signal in the 20 MHz capture
        noise = rng.normal(scale=np.sqrt(10), size=(len(sig), 2))
        rx = (sig + noise[:, 0] + 1j * noise[:, 1]).astype(np.complex64)
        hits = pp.detect_id_coherent(rx, FS, LAP, [0], power_floor=0)
        assert all(abs(h.sample - 2000) < 40 for h in hits)
        found += bool(hits)
    assert found >= 9


def test_noise_and_wrong_lap_give_nothing():
    rng = np.random.default_rng(3)
    noise = _channel(np.zeros(200_000, np.complex64), rng, snr_db=0, cfo_hz=0, delay=0)
    assert pp.detect_id(noise, FS, LAP, range(-8, 9)) == []
    other = pp.gfsk(pp.id_packet_bits(LAP ^ 0x000100), FS)
    rx = _channel(np.r_[np.zeros(1000, np.complex64), other], rng, 10, 0, 0)
    assert pp.detect_id(rx, FS, LAP, [0]) == []
    assert pp.detect_id_coherent(rx, FS, LAP, [0]) == []


def test_sweep_plan_covers_band_and_fits_scan_window():
    for band in ("unii1", "unii3"):
        plan = pp.sweep_plan(band)
        covered = [c for w in plan for c in w.channels]
        assert covered == list(range(pp.BANDS[band][1]))
        for w in plan:
            assert len(w.channels) <= pp.TRAIN_LENGTH
            assert w.dwell_s >= 2 * 1.28
            span = (w.channels[-1] - w.channels[0]) / 2
            assert span <= 8
    # one train must fit inside the 11.25 ms scan window
    sched = pp.train_schedule(range(pp.TRAIN_LENGTH))
    assert sched[-1][0] + 68 < pp.PAGE_SCAN_WINDOW_SLOTS * pp.SLOT_US

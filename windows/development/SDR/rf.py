"""Offline candidate pi/4-DQPSK waveform generation and synchronization."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import product

import numpy as np
from scipy.signal import correlate

# Apple patent US20190104424A1 supports these rates. Mapping and pulse shape are candidates.
SYMBOL_RATES = {4: 2_000_000, 8: 4_000_000}
PHASES = np.exp(1j * np.pi / 4 * np.array([1, 3, -1, -3]))
EDR_MAPPING = (0, 1, 2, 3)


@dataclass(frozen=True)
class Profile:
    rate: int
    bit_order: str = "big"
    mapping: tuple[int, ...] = EDR_MAPPING

    def __post_init__(self):
        if self.rate not in SYMBOL_RATES or self.bit_order not in ("big", "little"):
            raise ValueError("expected HDR4/HDR8 and big/little octet bit order")
        if sorted(self.mapping) != list(range(4)):
            raise ValueError(
                "mapping must be a permutation of the four phase increments"
            )


@dataclass(frozen=True)
class Candidate:
    profile: Profile
    reference_sample: int
    frequency_offset_hz: float
    sync_score: float
    payload: bytes


def samples_per_symbol(sample_rate, profile):
    quotient, remainder = divmod(sample_rate, SYMBOL_RATES[profile.rate])
    if quotient < 2 or remainder:
        raise ValueError(
            "sample rate must be an integer multiple of the symbol rate, at least 2x"
        )
    return int(quotient)


def phase_increments(data, profile):
    pairs = np.unpackbits(
        np.frombuffer(data, dtype=np.uint8), bitorder=profile.bit_order
    )
    dibits = 2 * pairs[::2] + pairs[1::2]
    return PHASES[np.asarray(profile.mapping)[dibits]]


def modulate(data, profile, sample_rate):
    """Generate rectangular-pulse complex IQ with an initial phase reference symbol."""
    sps = samples_per_symbol(sample_rate, profile)
    symbols = np.cumprod(np.r_[1, phase_increments(data, profile)])
    return np.repeat(symbols, sps).astype(np.complex64)


def detect_bursts(iq, block=64, threshold_db=10, min_samples=64, power_threshold=None):
    """Return half-open sample intervals based on mean power in nonoverlapping blocks."""
    if block < 1 or min_samples < 1 or threshold_db <= 0:
        raise ValueError(
            "block size, minimum burst length and threshold must be positive"
        )
    if power_threshold is not None and (
        not np.isfinite(power_threshold) or power_threshold <= 0
    ):
        raise ValueError("absolute power threshold must be positive and finite")
    iq = np.asarray(iq)
    if iq.ndim != 1:
        raise ValueError("IQ must be a one-dimensional complex sample stream")
    if not len(iq):
        return []
    power = np.abs(iq) ** 2
    starts = np.arange(0, len(iq), block)
    levels = np.add.reduceat(power, starts) / np.minimum(block, len(iq) - starts)
    if power_threshold is None:
        floor = max(float(np.median(levels)), np.finfo(np.float32).tiny)
        power_threshold = floor * 10 ** (threshold_db / 10)
    edges = np.flatnonzero(np.diff(np.r_[False, levels > power_threshold, False]))
    intervals = [
        (int(first * block), min(int(last * block), len(iq)))
        for first, last in edges.reshape(-1, 2)
    ]
    return [(first, last) for first, last in intervals if last - first >= min_samples]


def _search_burst(
    iq, interval, sync, payload_bytes, sample_rate, profile, min_sync, max_cfo
):
    first, last = interval
    sps = samples_per_symbol(sample_rate, profile)
    template = phase_increments(sync, profile)
    needed = len(template) + 4 * payload_bytes
    if last - first < (needed + 1) * sps:
        return None

    front = iq[first:last]
    # Evaluate every integer sample phase with a centered averaging aperture. A
    # full-symbol rectangular aperture makes the score insensitive to phase.
    aperture = max(1, sps // 2)
    center = (sps - aperture) // 2
    cumulative = np.r_[0j, np.cumsum(front, dtype=np.complex128)]
    filtered = (cumulative[aperture:] - cumulative[:-aperture]) / aperture
    min_energy = np.finfo(np.float64).tiny
    best = None
    for phase in range(sps):
        symbols = filtered[phase + center :: sps]
        if len(symbols) <= needed:
            continue
        delta = symbols[1:] * symbols[:-1].conj()
        magnitude = np.abs(delta)
        unit = delta / np.maximum(magnitude, min_energy)
        matched = correlate(unit, template, mode="valid", method="auto")
        eligible = len(delta) - needed + 1
        matched = matched[:eligible]
        cfo = np.angle(matched) * SYMBOL_RATES[profile.rate] / (2 * np.pi)
        score = np.abs(matched) / len(template)
        # Break clean-signal ties by favoring the aperture with highest power in
        # the sync section. This also suppresses candidates spanning zero samples.
        strength = np.convolve(magnitude, np.ones(len(template)), mode="valid")[
            :eligible
        ]
        usable = (abs(cfo) <= max_cfo) & (score >= min_sync) & (strength > min_energy)
        if not usable.any():
            continue
        rank = np.lexsort((strength, np.round(score, 10), usable))
        start = rank[-1]
        quality = (round(float(score[start]), 10), float(strength[start]))
        if best is None or quality > best[0]:
            payload = unit[start + len(template) : start + needed]
            corrected = payload * np.exp(
                -2j * np.pi * cfo[start] / SYMBOL_RATES[profile.rate]
            )
            constellation = PHASES[np.asarray(profile.mapping)]
            dibits = np.argmax((corrected[:, None] * constellation.conj()).real, axis=1)
            bits = np.empty(2 * len(dibits), dtype=np.uint8)
            bits[::2], bits[1::2] = dibits >> 1, dibits & 1
            packet = np.packbits(bits, bitorder=profile.bit_order).tobytes()
            best = (
                quality,
                Candidate(
                    profile,
                    int(first + phase + start * sps),
                    float(cfo[start]),
                    float(score[start]),
                    packet,
                ),
            )
    return best[1] if best else None


def search(
    iq,
    sample_rate,
    sync,
    payload_bytes,
    profiles,
    *,
    workers=1,
    min_sync=0.8,
    max_cfo=100_000,
    power_threshold=None,
):
    """Rank one candidate per burst and profile using a caller-supplied sync sequence."""
    iq = np.asarray(iq)
    if iq.ndim != 1 or not np.iscomplexobj(iq) or not np.isfinite(iq).all():
        raise ValueError("expected a one-dimensional stream of finite complex samples")
    if len(sync) < 4 or payload_bytes < 0 or not 0 < min_sync <= 1 or not max_cfo >= 0:
        raise ValueError(
            "invalid sync template, payload length, correlation threshold or CFO"
        )
    profiles = tuple(dict.fromkeys(profiles))
    for profile in profiles:
        samples_per_symbol(sample_rate, profile)
    block = 32
    bursts = detect_bursts(iq, block=block, power_threshold=power_threshold)
    padded = [
        (max(0, start - block), min(len(iq), end + block)) for start, end in bursts
    ]

    def evaluate(job):
        interval, profile = job
        return _search_burst(
            iq, interval, sync, payload_bytes, sample_rate, profile, min_sync, max_cfo
        )

    jobs = list(product(padded, profiles))
    if workers < 1:
        raise ValueError("workers must be positive")
    if workers == 1 or len(jobs) <= 1:
        candidates = list(map(evaluate, jobs))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            candidates = list(pool.map(evaluate, jobs))
    return sorted(
        (candidate for candidate in candidates if candidate is not None),
        key=lambda candidate: (-candidate.sync_score, candidate.reference_sample),
    )

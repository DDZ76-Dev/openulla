"""BR/EDR page-probe toolkit for the 5 GHz (UBO) page scan of AirPods Pro 3.

Status of the pieces (see research/UHI-ARCHITECTURE.md section 4.5):

* access code: the BT Core 6.3.3.1 construction. It is checked against the
  9B47 ACIB generator (Pro 3 0xe0f64, Durant 0xe0b90) by emulation in the
  tests (verified binary-level evidence).
* GFSK modulator, ID packet, page train and reply detector: Core-spec models.
  At 5 GHz they are hypotheses, because Durant logs a separate GFSK UBO power
  level but no 5 GHz modulation has been observed on air.
* channel raster: 1 MHz, channel 0 at the band's lower edge (static
  analysis). The per-band channel count is a runtime value.

Nothing here touches a radio. ``tx_buffer`` produces IQ that a TX-capable SDR
must only radiate inside a shielded enclosure at minimum power, or under an
experimental licence. A detector miss is never evidence that ULLA or 5 GHz
paging is unsupported.

Keep the LAP local: it is part of the earbuds' Bluetooth address.
"""

import argparse
import hashlib
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

PN = 0x83848D96BBCC54FC
BCH_G = 0o260534236651  # g(D) of the (64,30) expurgated BCH code, degree 34
GIAC = 0x9E8B33
SYMBOL_RATE = 1_000_000
SLOT_US = 625
HALF_SLOT_US = 312.5
PAGE_SCAN_INTERVAL_SLOTS = 0x800  # 1.28 s; rkof 0x5d926 -> vendor 0xFF7E
PAGE_SCAN_WINDOW_SLOTS = 0x12  # 11.25 ms
TRAIN_LENGTH = 16  # page train length in the 2.4 GHz kernel

# Lower band edges used for channel 0, in MHz. Counts are hypotheses.
BANDS = {
    "ism": (2402, 79),
    "unii1": (5157, 88),
    "unii3": (5731, 113),
}

ACIB_GENERATORS = {
    # sha256 of acib.bin: (generator entry, label)
    "c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047": (
        0xE0F64,
        "AirPods Pro 3 / Max 2 9B47 ACIB",
    ),
}
DURANT_PN_LO_LITERAL = 0xBBCC54FC


def _parity(info30):
    """Remainder of info30(D) * D^34 mod g(D)."""
    reg = info30 << 34
    for bit in range(63, 33, -1):
        if reg >> bit & 1:
            reg ^= BCH_G << (bit - 34)
    return reg


def sync_word(lap):
    """64-bit sync word, bit i = i-th bit on air (s0 first)."""
    if not 0 <= lap < 1 << 24:
        raise ValueError("LAP must be 24 bits")
    barker = 0b101100 if not lap >> 23 & 1 else 0b010011  # a24..a29 = 001101 / 110010
    info = lap | barker << 24  # a0..a29
    x = info ^ (PN >> 34)
    codeword = x << 34 | _parity(x)
    return codeword ^ PN


def preamble_bits(sync):
    """Four-bit preamble chosen by the first sync bit (1010 or 0101 on air)."""
    return [1, 0, 1, 0] if sync & 1 else [0, 1, 0, 1]


def id_packet_bits(lap):
    """68-bit ID packet: preamble + sync word, in transmission order."""
    sync = sync_word(lap)
    return preamble_bits(sync) + [sync >> i & 1 for i in range(64)]


class FirmwareGenerator:
    """The ACIB access-code generator run under Unicorn (one emulator per image).

    The generator writes the low (parity) and high words separately. The
    halves are combined the same way ``sync_word`` numbers its bits.
    """

    RAM, STOP = 0x20000000, 0x28000000

    def __init__(self, acib, entry=None):
        from unicorn import UC_ARCH_ARM, UC_MODE_THUMB, Uc

        self.entry = find_generator(acib) if entry is None else entry
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.uc.mem_map(0, (len(acib) + 0xFFFF) & ~0xFFFF)
        self.uc.mem_write(0, acib)
        self.uc.mem_map(self.RAM, 0x1000)
        self.uc.mem_map(self.STOP, 0x1000)

    def __call__(self, lap):
        from unicorn.arm_const import (
            UC_ARM_REG_LR,
            UC_ARM_REG_PC,
            UC_ARM_REG_R0,
            UC_ARM_REG_R1,
            UC_ARM_REG_R2,
            UC_ARM_REG_SP,
        )

        ram, stop = self.RAM, self.STOP
        for reg, val in (
            (UC_ARM_REG_R0, lap),
            (UC_ARM_REG_R1, ram + 0x10),
            (UC_ARM_REG_R2, ram + 0x14),
            (UC_ARM_REG_SP, ram + 0xF00),
            (UC_ARM_REG_LR, stop | 1),
        ):
            self.uc.reg_write(reg, val)
        self.uc.emu_start(self.entry | 1, stop, count=10_000)
        if self.uc.reg_read(UC_ARM_REG_PC) != stop:
            raise RuntimeError("generator did not return")
        lo, hi = struct.unpack("<II", self.uc.mem_read(ram + 0x10, 8))
        return hi << 32 | lo


def firmware_sync_word(acib, lap, entry=None):
    """One-shot convenience wrapper around ``FirmwareGenerator``."""
    return FirmwareGenerator(acib, entry)(lap)


def find_generator(acib):
    """Locate the generator: known hash first, else by its literal pool."""
    known = ACIB_GENERATORS.get(hashlib.sha256(acib).hexdigest())
    if known:
        return known[0]
    pool = acib.find(struct.pack("<II", DURANT_PN_LO_LITERAL, 0x85713DA9))
    if pool < 0:
        raise ValueError("no access-code generator literal pool found")
    # Same code layout as the Pro 3 copy: entry = pool - 0x90.
    return pool - (0xE0FF4 - 0xE0F64)


# ---------------------------------------------------------------- waveform


def gaussian_taps(sps, bt=0.5, span=3):
    import numpy as np

    t = np.arange(-span * sps, span * sps + 1) / sps
    sigma = np.sqrt(np.log(2)) / (2 * np.pi * bt)
    taps = np.exp(-(t**2) / (2 * sigma**2))
    return taps / taps.sum()


def gfsk(bits, sample_rate, h=0.32, bt=0.5):
    """Complex baseband GFSK, 1 Msym/s; bit 1 = positive deviation."""
    import numpy as np

    sps, rem = divmod(sample_rate, SYMBOL_RATE)
    if rem or sps < 2:
        raise ValueError("sample rate must be an integer multiple of 1 MHz, >= 2x")
    nrz = np.repeat(2 * np.asarray(bits, dtype=float) - 1, sps)
    freq = np.convolve(nrz, gaussian_taps(sps, bt), mode="same")
    phase = np.pi * h * np.cumsum(freq) / sps
    return np.exp(1j * phase).astype(np.complex64)


def channel_mhz(band, index):
    lower, count = BANDS[band]
    if not 0 <= index < count:
        raise ValueError(f"{band} channel {index} outside 0..{count - 1}")
    return lower + index


# ---------------------------------------------------------------- probe plan


@dataclass(frozen=True)
class Window:
    center_mhz: float
    channels: tuple  # channel indices inside the SDR window
    dwell_s: float


def sweep_plan(band, sdr_bandwidth_mhz=20, guard_mhz=2, scan_cycles=2):
    """Split a band into SDR windows; each is held for ``scan_cycles`` scan intervals.

    A window holds at most ``TRAIN_LENGTH`` channels so that one page train
    (16 slots = 10 ms) fits inside the 11.25 ms page-scan window.
    """
    lower, count = BANDS[band]
    usable = min(int(sdr_bandwidth_mhz - 2 * guard_mhz), TRAIN_LENGTH)
    dwell = scan_cycles * PAGE_SCAN_INTERVAL_SLOTS * SLOT_US / 1e6
    plan = []
    for start in range(0, count, usable):
        chans = tuple(range(start, min(start + usable, count)))
        centre = lower + chans[0] + len(chans) // 2  # whole MHz
        plan.append(Window(centre, chans, dwell))
    return plan


def train_schedule(channels):
    """Standard page train: two IDs per TX slot (0 and 312.5 us), then an RX slot.

    Returns [(time_us, channel_index)] for one train (len(channels) IDs).
    """
    sched = []
    for k, ch in enumerate(channels):
        pair, second = divmod(k, 2)
        sched.append((pair * 2 * SLOT_US + second * HALF_SLOT_US, ch))
    return sched


def tx_buffer(lap, window, sample_rate, repeats=1, h=0.32):
    """IQ for ``repeats`` page trains over the window, digitally offset per channel."""
    import numpy as np

    lower, _ = _band_of(window)
    burst = gfsk(id_packet_bits(lap), sample_rate, h=h)
    sched = train_schedule(window.channels)
    train_us = (sched[-1][0] // (2 * SLOT_US) + 1) * 2 * SLOT_US
    total = int(round(train_us * 1e-6 * sample_rate)) * repeats
    out = np.zeros(total, dtype=np.complex64)
    n = np.arange(len(burst))
    for r in range(repeats):
        base_us = r * train_us
        for t_us, ch in sched:
            start = int(round((base_us + t_us) * 1e-6 * sample_rate))
            offset_hz = (lower + ch - window.center_mhz) * 1e6
            out[start : start + len(burst)] += burst * np.exp(
                2j * np.pi * offset_hz * (start + n) / sample_rate
            ).astype(np.complex64)
    return out


def _band_of(window):
    for name, (lower, count) in BANDS.items():
        if lower <= window.center_mhz <= lower + count:
            return lower, name
    raise ValueError("window centre outside known bands")


# ---------------------------------------------------------------- detection


@dataclass(frozen=True)
class Hit:
    sample: int
    channel_offset_mhz: int
    score: float


def detect_id(
    iq, sample_rate, lap, offsets_mhz, threshold=0.6, h=0.32, power_floor=4.0
):
    """Find ID packets for ``lap`` at the given channel offsets from the SDR centre.

    Mixes each offset to baseband, low-pass filters to about 1 MHz, FM
    discriminates, and takes the Pearson correlation of the instantaneous
    frequency with the ideal ID frequency track. A carrier offset becomes a
    DC term, which the correlation removes, so no CFO search is needed.
    Windows whose mean power is below ``power_floor`` times the capture's
    median windowed power score zero (silence, not a match).
    """
    import numpy as np
    from scipy.signal import fftconvolve, firwin

    ref_iq = gfsk(id_packet_bits(lap), sample_rate, h=h)
    ref = np.angle(ref_iq[1:] * np.conj(ref_iq[:-1]))
    ref = ref - ref.mean()
    ref /= np.linalg.norm(ref)
    m = len(ref)
    ones = np.ones(m)
    lp = firwin(129, 0.8e6, fs=sample_rate)
    n = np.arange(len(iq))
    hits = []
    for off in offsets_mhz:
        bb = iq * np.exp(-2j * np.pi * off * 1e6 * n / sample_rate)
        bb = fftconvolve(bb, lp, mode="same")
        f = np.angle(bb[1:] * np.conj(bb[:-1]))
        s1 = np.convolve(f, ones, mode="valid")
        s2 = np.convolve(f * f, ones, mode="valid")
        var = np.maximum(s2 - s1 * s1 / m, 1e-12)
        corr = fftconvolve(f, ref[::-1], mode="valid")
        score = corr / np.sqrt(var)
        power = np.convolve(np.abs(bb[1:]) ** 2, ones, mode="valid")
        quiet = power < max(power_floor * np.median(power), 1e-6 * power.max())
        score[quiet] = 0
        hits += _peaks(score, threshold, m, off)
    return sorted(hits, key=lambda x: x.sample)


def detect_id_coherent(
    iq,
    sample_rate,
    lap,
    offsets_mhz,
    threshold=0.5,
    h=0.32,
    segments=4,
    cfo_hz=(-150e3, 150e3, 20e3),
    power_floor=4.0,
):
    """More sensitive ID search: segment-coherent correlation over a CFO grid.

    The 68 us reference is cut into ``segments`` pieces, each correlated
    coherently; magnitudes are summed (noncoherent combining), so residual
    carrier offset only has to be within about +-10 kHz of a grid point.
    The score is normalised to 1 for a clean, matching ID packet.
    """
    import numpy as np
    from scipy.signal import fftconvolve, firwin

    ref = gfsk(id_packet_bits(lap), sample_rate, h=h)
    m = len(ref)
    cuts = np.linspace(0, m, segments + 1).astype(int)
    lp = firwin(129, 0.8e6, fs=sample_rate)
    n = np.arange(len(iq))
    lo, hi, step = cfo_hz
    grid = np.arange(lo, hi + step / 2, step)
    hits = []
    for off in offsets_mhz:
        bb = fftconvolve(
            iq * np.exp(-2j * np.pi * off * 1e6 * n / sample_rate), lp, mode="same"
        )
        power = np.convolve(np.abs(bb) ** 2, np.ones(m), mode="valid")
        valid = len(power)
        best = np.zeros(valid)
        for cfo in grid:
            r = ref * np.exp(2j * np.pi * cfo * np.arange(m) / sample_rate)
            acc = np.zeros(valid)
            for a, b in zip(cuts[:-1], cuts[1:]):
                seg = np.conj(r[a:b][::-1])
                c = fftconvolve(bb, seg, mode="valid")[a : a + valid]
                acc += np.abs(c)
            best = np.maximum(best, acc)
        score = best / np.sqrt(m * np.maximum(power, 1e-30))
        quiet = power < max(power_floor * np.median(power), 1e-6 * power.max())
        score[quiet] = 0
        hits += _peaks(score, threshold, m, off)
    return sorted(hits, key=lambda x: x.sample)


def _peaks(score, threshold, spacing, off):
    """Local maxima above threshold, at least ``spacing`` samples apart."""
    import numpy as np

    out = []
    for i in np.flatnonzero(score > threshold):
        if out and i - out[-1].sample < spacing:
            if score[i] > out[-1].score:
                out[-1] = Hit(int(i), off, float(score[i]))
            continue
        out.append(Hit(int(i), off, float(score[i])))
    return out


def replies(hits, own_tx_samples, sample_rate, tolerance_us=12):
    """Hits that arrive one slot (625 us) after one of our own ID bursts."""
    slot = SLOT_US * 1e-6 * sample_rate
    tol = tolerance_us * 1e-6 * sample_rate
    own = sorted(own_tx_samples)
    out = []
    for hit in hits:
        for s in own:
            if abs(hit.sample - s - slot) <= tol:
                out.append(hit)
                break
    return out


# ---------------------------------------------------------------- CLI


def _lap(text):
    value = int(text, 16)
    if not 0 <= value < 1 << 24:
        raise argparse.ArgumentTypeError("LAP is 6 hex digits")
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="compare spec sync word with ACIB emulation")
    v.add_argument("acib", type=Path, nargs="+")
    p = sub.add_parser("plan", help="print the sweep plan for a band")
    p.add_argument("--band", choices=sorted(BANDS), default="unii1")
    p.add_argument("--sdr-bandwidth", type=float, default=20)
    t = sub.add_parser("tx", help="write one window's page-train IQ (cf32)")
    t.add_argument("--lap", type=_lap, required=True)
    t.add_argument("--band", choices=sorted(BANDS), default="unii1")
    t.add_argument("--window", type=int, default=0)
    t.add_argument("--rate", type=int, default=20_000_000)
    t.add_argument("--repeats", type=int, default=1)
    t.add_argument("out", type=Path)
    d = sub.add_parser("detect", help="search a cf32 capture for ID packets")
    d.add_argument("--lap", type=_lap, required=True)
    d.add_argument("--rate", type=int, default=20_000_000)
    d.add_argument("--offsets", default="-8:8", help="MHz range a:b")
    d.add_argument(
        "--fast", action="store_true", help="FM-discriminator search (needs ~+9 dB)"
    )
    d.add_argument("capture", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "verify":
        laps = [GIAC, 0x9E8B00, 0, 0xFFFFFF, 0x123456, 0x800000, 0x7FFFFF]
        ok = True
        for path in args.acib:
            gen = FirmwareGenerator(path.read_bytes())
            bad = [hex(lap) for lap in laps if gen(lap) != sync_word(lap)]
            ok &= not bad
            print(f"{path.name}: generator {gen.entry:#x}: {'match' if not bad else bad}")
        return 0 if ok else 1
    if args.cmd == "plan":
        for i, w in enumerate(sweep_plan(args.band, args.sdr_bandwidth)):
            lo = channel_mhz(args.band, w.channels[0])
            hi = channel_mhz(args.band, w.channels[-1])
            print(
                f"window {i}: centre {w.center_mhz:.1f} MHz, channels "
                f"{w.channels[0]}-{w.channels[-1]} ({lo}-{hi} MHz), hold {w.dwell_s:.2f} s"
            )
        return 0
    if args.cmd == "tx":
        import numpy as np

        w = sweep_plan(args.band)[args.window]
        buf = tx_buffer(args.lap, w, args.rate, args.repeats)
        buf.astype(np.complex64).tofile(args.out)
        print(f"wrote {len(buf)} samples, centre {w.center_mhz:.1f} MHz")
        print("Radiate only in a shielded enclosure at minimum power.")
        return 0
    if args.cmd == "detect":
        import numpy as np

        a, b = (int(x) for x in args.offsets.split(":"))
        iq = np.fromfile(args.capture, dtype=np.complex64)
        search = detect_id if args.fast else detect_id_coherent
        for hit in search(iq, args.rate, args.lap, range(a, b + 1)):
            print(
                f"{hit.sample / args.rate * 1e3:10.3f} ms  offset {hit.channel_offset_mhz:+d} MHz"
                f"  score {hit.score:.2f}"
            )
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())

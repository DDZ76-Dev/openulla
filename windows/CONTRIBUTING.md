# Contributing

The most valuable contribution right now is **one over-the-air test with a
TX/RX SDR**. Everything that can be done from Windows, from the firmware and
from ordinary Bluetooth hardware is already done (see
[`research/NEXT.md`](research/NEXT.md)).

## Wanted: the 5 GHz page-probe test

**Question:** do stock AirPods Pro 3 answer a BR/EDR page in UNII-1
(5157–5244 MHz) after a host sends AAP `0x25`?

A reply settles this and gives the scan channel and timing. See
`research/UHI-ARCHITECTURE.md` §4.3–4.5 for the analysis behind it.

**You need:**
- AirPods Pro 3, paired to Windows with [NTPods](https://github.com/arctumn/ntpods)
  running.
- A full-duplex AD936x SDR (LibreSDR, AntSDR E310, USRP B2x0 and similar).
  A 20 MS/s stream is enough.
- **A shielded enclosure** or a cabled/attenuated setup. Do not radiate an
  uncertified transmitter in UNII-1 in the open.

**Steps:**
1. Find the buds' LAP: the lower 24 bits of their Bluetooth address. Keep
   it private and do not post it.
2. Generate one window of page trains:
   `python development/ULLA/page_probe.py tx --lap <LAP> --window 0 --repeats 256 w0.cf32`
   (`page_probe.py plan` lists all 6 windows).
3. Trigger the 5 GHz mode from Windows with a fresh random key:
   `python development/ULLA/ntpods_ulla_probe.py --start5g --band 1 --observe 10`
   An empty `0x25` reply means it was accepted.
4. Within about 30 s, transmit `w0.cf32` at the window centre while
   recording the same band. Transmit and record at the same time, at
   minimum power.
5. Search the recording:
   `python development/ULLA/page_probe.py detect --lap <LAP> --offsets=-8:7 rx.cf32`
   Our own IDs show up at the train times. **A reply** is an extra hit
   about 625 µs after one of ours, on the same offset.
6. Repeat for windows 1–5.

**Reporting:** open an issue with your SDR model, sample rate, which windows
you swept, and the detector output (times, offsets and scores only).
- **Do not attach** IQ recordings or anything containing addresses.
- **A negative result is still useful,** but it is not proof that ULLA is
  unsupported: the channel numbering or the 5 GHz modulation could differ
  from the hypotheses.

## Other help

- **Static analysis:** open items are listed in `research/NEXT.md`.
  - Say which evidence level a result has: hardware, binary, static or
    hypothesis.
  - Cite offsets and firmware build/hash. Do not paste decompiled Apple code
    or firmware bytes.
- **Code:** tests go in `tests/`. Run the suite as in the README.

## Rules

- No Bluetooth addresses, link or ULLA keys, IRKs, captures or traces, and
  no Apple firmware. `scripts/check_publish.py` runs as a pre-commit hook;
  install it with
  `printf '#!/bin/sh\nexec python scripts/check_publish.py\n' > .git/hooks/pre-commit`.
- Never send an all-zero `0x25` key: it makes the firmware assert.
- Do not flash AirPods firmware.

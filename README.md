# OpenULLA for Windows: AirPods Pro 3

Research and tooling toward Apple's ultra-low-latency audio (ULLA) for stock
AirPods Pro 3 from a Windows PC. The control path builds on
[NTPods](https://github.com/arctumn/ntpods); the protocol work builds on
[OpenULLA](https://github.com/mstampfli/openulla) and its forks.

**Status:** research. It does not play ULLA audio yet. The current state and
the next steps are in [`research/NEXT.md`](research/NEXT.md). Findings and
evidence levels (hardware, binary, static, hypothesis) are in
[`research/PROGRESS.md`](research/PROGRESS.md) and
[`research/UHI-ARCHITECTURE.md`](research/UHI-ARCHITECTURE.md).

## What is established

- **Trigger from Windows [hardware].** The 5 GHz mode (AAP `0x25`, "start
  5G scan") can be triggered from Windows over NTPods' AAP channel with a
  host-chosen key. Stock Pro 3 firmware accepts it.
- **The link [static analysis].** The 5 GHz (UBO) link is a BR/EDR page that
  the host starts directly in UNII-1 or UNII-3. It uses the standard access
  code (checked by emulating the firmware routine) and an R1 page scan.
- **Encryption.** The session key is the 0x25 key, which the buds keep apart
  from their pairing key [hardware]. Packets use standard BR/EDR Secure
  Connections AES-CCM. No device-unique secret has been found.
- **Not yet observed on air:** any 5 GHz exchange. That needs a TX/RX SDR in
  a shielded setup (`development/ULLA/page_probe.py` is ready for it).

## Layout

| Path | What |
|---|---|
| `development/ULLA/` | Probes (`ntpods_ulla_probe.py`), firmware replay and emulation, 5 GHz page-probe toolkit, HCI trace decoder, Windows link tools |
| `development/SDR/` | Offline waveform/IQ helpers |
| `development/NTPods-Enhanced/` | Additions for NTPods |
| `tests/` | `pytest` suite |
| `scripts/` | Upstream reference sync, privacy check |

## Setup

This tree lives in `windows/` of the
[DDZ76-Dev/openulla](https://github.com/DDZ76-Dev/openulla) fork of
[Colorfulshadow/openulla](https://github.com/Colorfulshadow/openulla). The
tools import OpenULLA from the fork root automatically.

1. Optional for the PCM staging tools:
   `git clone https://github.com/Colorfulshadow/airpods5-ulla-research windows/repos/airpods5-ulla-research`.
   `scripts/Update-Repositories.ps1` clones all reference repos listed in
   `scripts/repositories.json`.
2. Firmware is **not** included. The tools that need it expect
   `%TEMP%\airpods-ulla-assets` (see `development/ULLA/firmware_inventory.py`).
3. Run the tests:
   `uv run --python 3.12 --with pytest --with numpy --with scipy --with capstone --with unicorn==2.1.4 python -m pytest tests -q -p no:faulthandler`

## Safety and privacy

- **What is not in this repository:** captures, HCI traces, logs, Bluetooth
  addresses and keys, Apple firmware, and decompiled firmware.
  `scripts/check_publish.py` runs as a pre-commit hook to enforce this.
- **Live probes** talk to your own paired AirPods only. Never send an
  all-zero `0x25` key: it triggers a firmware assert.
- **Do not cycle the Windows Bluetooth radio** while the NTPods AAP driver is
  loaded. It can wedge the driver until a reboot.
- **RF transmission** with `page_probe.py tx` output is only for a shielded
  enclosure at minimum power, or under an experimental licence.

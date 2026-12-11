# ULLA research progress

## December 10, 2026 (late) · Live Pro 3 start over the installed NTPods driver

### Upstream review

- New forks in `scripts/repositories.json`, first reviewed this session:
  `ranaaditya/openulla` at `454cc316c838a43389d43379668556fcb0730634`
  (193 commits, 2026-10-23) and `dberweger2017/openulla` at
  `dca1f1d0c580c3d35c35a34f13dc5c36992798cf` (17 commits, docs and tools).
  Both are Apache-2.0. ranaaditya's `docs/protocol.md` §2 and
  `docs/measurements.md` §§2–4, 6, 11 document on **Pro 2 USB-C 9A348 with
  Linux/BlueZ + Intel AX211**: AAP service 4 opened without authentication,
  `04 00 04 00 36 00 00` answered by `0x37` status 0, a second start
  ignored, recovery on channel close, and a baseband drop ~30 s after the
  probe closed its channel (not isolated). Its `evidence/` holds two M1-Mac
  PacketLogger *summaries* (no raw captures, no ULLA session). Treat these as
  their reported results; not reproduced here except as noted below.

### Windows control entry: resolved

- The "already installed L2CAP interface" exists on this PC: the NTPods
  test-signed KMDF profile driver `ntpodsaap.inf` 1.0.4.0 is bound to the
  Pro 3 AAP devnode (`BTHENUM\{74EC2172-…}`, status OK) and opens PSM
  `0x1001` via `BRB_L2CA_OPEN_CHANNEL`. The handle is exclusive and held by
  `ntpodsd`, which exposes a raw proxy on `\\.\pipe\NTPods-l2cap-rx/-tx`
  (u16-LE length + raw AAP bytes; daemon already performed the service-4
  handshake). No driver was installed or changed this session.
- `development/ULLA/ntpods_ulla_probe.py` (written last session, extended now)
  attaches to the proxy, sends `0x36`, waits 3 s for `0x37`, sends `0x3C`
  stop, and with `--observe` records every inbound opcode (no payloads) and
  daemon connected/stale transitions. `--send-nothing` is the attach-only
  control. Unit tests: `tests/test_ntpods_probe.py` (3 pass).

### Live results, stock Pro 3 (firmware 9B47), Windows host (verified hardware)

| Run (UTC) | Sent | `0x37` within 3 s | Driver channel lost | Source |
| --- | --- | --- | --- | --- |
| 01:23:10 | 0x36 m0, 0x3C | not recorded | +29.1 s, reconnect +6 s | daemon.log only |
| 01:24:12 | 0x36 m0, 0x3C | not recorded | +28.4 s, reconnect +5 s | daemon.log only |
| 01:50:36 | 0x36 m0, 0x3C | **none** | +28.8 s, reconnect at +32.8 s | `captures/pro3-aap/ulla-start-*.json` |
| 01:51:53 | nothing (control, 60 s) | n/a | **none**; live frames 0x52, 0x04 | `captures/pro3-aap/control-attach-*.json` |

- After the 01:50 start, no inbound AAP frame arrived until the reconnect.
  The daemon's driver status went `Ok(0)` (disconnected), it logged "no
  longer connected (OS)", reopened the channel and forced an A2DP/HFP route
  rebuild. The user, wearing the buds, **heard noise cancellation switch off
  during the start runs**; exact timing relative to the send was not captured.
- Caveat: before 01:50 the channel had delivered no data for ~22 min, but run
  01:23 began with data 14 s old and dropped the same way, and the control
  showed live data on the same path.
- Interpretation (hypothesis): unlike 9A348/Linux, 9B47 Pro 3 did not answer
  `0x36` over this host, and the ~28 s loss matches the order of Pro 3's
  `0x3266e` 700 × 10 ms flow-off timer (7 s) only loosely; it is closer to
  the fork's ~30 s drop. Not discriminated: whether `0x36` or `0x3C` causes
  the loss, whether the drop is an L2CAP close or ACL loss (no HCI trace),
  and whether a status reply is withheld for this peer/role (multipoint: an
  iPhone and a third device are also registered on the buds).

### Vision Pro 24M372 full IPSW (static, inventory only)

- `firmware/VisionPro/Apple_Vision_Pro_M5_27.0.1_24M372_Restore.ipsw`,
  12,919,790,635 bytes, SHA-256
  `e2813de149090758f1e43e0e8d4d510dd0c0c75ac9d844ee0d14e3828ce578ff`,
  116 ZIP entries, central directory readable. Same build as the ACIB/PHYB
  already analysed.
- System volume `043-05722-543.dmg.aea` (12.21 GB) is AEA profile 1 with
  `com.apple.wkms.fcs-key-url` on `wkms-public.apple.com`. Its manifest
  `Firmware/043-05722-543.dmg.aea.mtree` (IM4P → pbze/LZFSE → text mtree,
  347,487 paths) lists the source-side stack: `/usr/sbin/bluetoothd`,
  `/usr/sbin/bluetoothaudiod`, `/usr/sbin/BlueTool`, `/usr/sbin/BTLEServer`,
  `/usr/libexec/audioaccessoryd`, `/usr/libexec/audiomxd`,
  `System/Library/Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver`, and the
  arm64e `dyld_shared_cache` (76 subcaches). No file is named for ULLA.
- Decrypted with blacktop `ipsw` v3.1.761 (Windows x86_64 zip SHA-256
  `8ae72198fa9c4ad20d0e0e70c354d82e3a6f320ce9456370eaa22e32a7d6dd5d`, matched
  the release `checksums.txt`; installed at `tools/ipsw/bin`, MIT licence kept)
  via `ipsw fw aea` (pure-Go, public FCS key) → APFS volume
  `Eclipse24M372.N301aOS` (17,639,145,472 bytes), read with 7-Zip 23.01 in
  WSL. Working copies are kept outside OneDrive in the session scratch folder.
  `ipsw extract --files` fails on Windows (tries to mount under `/tmp`).
- First pass (strings only): `bluetoothd` contains the source-side ULLA client
  (`MobileBluetooth_base/Server/ulla/ULLAClient.mm`), links
  `/usr/lib/libULLAConcierge.dylib` (in the dyld cache), and logs the bring-up
  sequence `Start ULLA → ULLA Start Session → Session Start Confirm → Session
  Started → Start Stream → Stream Start Confirm → Publishing ULLA Audio
  Device`. Preconditions it logs include "2.4 connection should be
  disconnected before starting a ULLA session", "UTP is not connected",
  allowed bands from a `RegulatoryInfoRequest`, a 5G band from
  `SetFrequencyBandToUse`, and messages to a "ULLA manager" over "UHI".
  Classic and Lite modes with a Classic→Lite transition alert also appear.
  No disassembly yet.

### Vision Pro source architecture (static, strings and symbols only)

- The controller image analysed in earlier sessions came from
  `Firmware/n301aw3btulla/ftab.bin` (3,467,819 bytes), a dedicated "BT ULLA"
  chip firmware, separate from `Firmware/n301abora/Release/ftab.bin`
  (32,549,540 bytes, presumably the main Wi-Fi/BT combo). **On Vision Pro,
  ULLA runs on its own Apple radio chip.**
- `/usr/lib/libULLAConcierge.dylib` (dyld cache image 4244, v49; extracted with
  `ipsw dyld extract`) manages that chip: `ULLAChipManager` (states
  Unmanaged/Booting/Booted/LogCollection/Exception, `_postBootConfiguration`),
  `ULLAConcierge` (`boot`, `pushCalibration`, `pushPowerTable`,
  `pushMACAddress`, `sikPublicKey`, `sendHCIMessage:`, `sendUHIRawMessage:`,
  `sendToAACPManager:`, `sendToBTConnectionManager:`,
  `sendToBTULLAManager:`), `ULLATransport` (firmware/hardware presence,
  config blobs, crash handling) and a "UHI" command/event transport
  (`UHICommand`/`UHIEvent` with group id/opcode id, multi-part payloads).
  Events include `UHIULLAManagerEvent` and `UHISIKBlobEvent`; the library
  imports `_aks_sik_attest` (AppleKeyStore SIK attestation). The SIK blob's
  role in session security is unresolved.
- `bluetoothd` (`Server/ulla/ULLAClient.mm`) holds the UHI message names.
  - Connection Manager: Set Allowed Bands(/Complete), Create 5G Connection,
    5G Connection Complete, Disconnect Complete, Profile Bringup Complete,
    Change Connection Band, Band Change Event, Set Channel Classification,
    Get Channel Map/Channel Map Report, Send Country Code, Send SAR Mode,
    Set Band Edges, BSP Notify Channel Quality/Band Switch Request/Reject,
    RTKit logging, Timestamp, Debug.
  - ULLA Manager: Session Start/Confirm, Session End/Confirm, Stream
    Start/Confirm, Stream End/Confirm, Get Metrics/Metrics Event, Start
    Stats, Lite Transition (+Thresholds), Source KPIs, Source
    Underrun/Overrun, Need To Restart Ulla, stats retrieval.
  - Source states: Waiting To Start 5G → 5G Connecting → 5G Connection Ready
    → Ready To Start Session → Starting Session → In Session → Starting
    Stream → Stopping Stream → Stopping Session (+ Logs Collection, Mode
    Switch).
  - Teardown reasons: LSTO, Source Disconnect, Underrun, Overrun, Buds Back
    In Case.
  - Preconditions logged before "Starting ULLA": system ready; 2.4G
    connection up with AACP; allowed bands from a UCM `RegulatoryInfoRequest`
    (country code, UNII-1/3/5A–5D, `regionCodes0x7512.plist`); band to use =
    5G from `SetFrequencyBandToUse`; UTP connected; and "2.4 connection
    should be disconnected before starting a ULLA session". The local device
    reports a separate "5G Address".
  - Fallback UI: "These AirPods are not optimized for Apple Vision Pro" when
    A2DP is used instead of ULLA; a Classic→Lite mode-change alert.
- UHI transport: `ULLATransport` reaches the chip through an IOKit plugin
  of a driver named "durant" (`IOCreatePlugInInterfaceForService`), not
  through the main controller's HCI. Boot is personalised: it reads chip ID,
  revision, board ID, ECID, boot nonce/hash, security domain/mode,
  production mode and minimum epoch, then downloads config blobs. Event
  classes carried over UHI (5-hex-digit UHIEventID): CommandComplete, HCI,
  **AACPManager**, ConnectionManager, ULLAManager, SIKBlob, BlobDataDownload,
  InitDone, TimedSleep, Passthrough, MessageLoopback. An AACP-manager event
  class means the ULLA chip side produces or consumes AAP traffic that
  `bluetoothd` relays. Whether AAP `0x36` itself originates there is open.
- Working model (hypothesis): the source brings up a separate 5 GHz
  connection from the ULLA chip to the buds (Create 5G Connection), then
  runs the session and stream on it, with the ordinary 2.4 GHz link torn
  down. This fits the Pro 3 trace below, where the buds abandon the
  BR/EDR link ~4.3 s after `0x36`. Message ordering relative to AAP `0x36`
  and the UHI group/opcode numbers are not yet established (needs
  disassembly of `ULLAClient` and the concierge's AACP routing).

### AAP 0x25 "start 5G scan" on stock Pro 3 (verified hardware, 2026-12-11 UTC)

Windows restart cleared the NTPods AAP Code 14; `ntpodsd` was started by
hand (its login autostart did not run). The probe sent
`ntpods_ulla_probe.py --start5g` with defaults (address = local radio, MSB
first; allowedBands 0x07; band bit 0x02; fresh random key, not recorded).

| run (UTC) | reply to 0x25 | other inbound after send | link |
| --- | --- | --- | --- |
| 03:18:58 | `0x25`, empty body, +31 ms | `0x09` (5 B) + `0x17` (58 B) at +3.48 s | stayed connected 40 s |
| 03:20:29 | `0x25`, empty body, +969 ms | `0x52` (5 B) at +6.4 s (also seen unsolicited in controls) | stayed connected 30 s |
| control 03:19:xx | (nothing sent) | only cached 0x09/0x04 at attach | connected |

- Unlike 0x36, **0x25 does not drop the BR/EDR link**. The buds acknowledge
  it with an empty 0x25. This is consistent with the Vision Pro order:
  0x25 → buds scan on 5 GHz while 2.4 GHz stays up → source sends Create 5G
  Connection.
- **The empty 0x25 reply is the accept path (binary-level).** Pro 3 9B47
  rkof task handler `0xe40bc` (posted by `0xe3324`; key words loaded by the
  outlined helper `0x1d3370`) works as follows:
  - band bit 0 → reset state and exit **without** a reply;
  - otherwise state 3, record source + 0x25 address, start band/scan setup
    (`0xa9a8c`, `0xa19b0(1)`, `0xd7d18(1)`, `0x7eeec(band<<8|2)`,
    `0x30f0c`/`0x30de8(allowedBands)`, `0xa0fac(1)`);
  - key: if non-zero (`0x1cd16e` = 16-byte all-zero test via `0x1a22a6`),
    **store it for the 0x25 address** with `0xa2724(addr, key, 4)`, with no
    check;
  - if all zero, require a stored key (persistent record type 1, flag 0xF0,
    `0xa2ba0`), else firmware assert `0x1cc820`;
  - then add pairing-table records (`0xa2b24`, type 2, 0x14 bytes) and send
    AAP 0x25 via `0x7a8d8` if the AAP session exists.

  So both live runs stored our random key and entered scan setup. Probe now
  refuses an all-zero key.
- Still not shown on hardware: actual 5 GHz RF activity after the reply.
- **Bands traced** (UHI-ARCHITECTURE §3.1a):
  - 0x25 allowedBands → vendor HCI 0xFF79/0xFF7A (Pro 3 ACIB handlers
    `0x193f4`/`0x19528`, tables `0xf1928`/`0xf1230`);
  - mask bit0 ISM, bit1 UNII-1, bit2 UNII-3, bit3 UNII-4 (rejected),
    bits4–7 UNII-5a–d;
  - US Pro 3 (`countryCodes0x2027.plist`): UNII-1 5157–5245 MHz and UNII-3
    5731–5844 MHz, no 6 GHz.

  Scan timing (static analysis, 2026-12-11): **not resolved**.
  - The rkof scan starts are async actor events (`0xa0e00`, `0xa0b94`) with
    no interval constants.
  - ACIB rebuilds the channel bitmaps (`0x4522c`) and sends the mask to the
    peer by LMP 0x7B/0x7F (`0x22d00`), along with two u16 values set by
    vendor HCI 0xFF3A (`0x1c83c`). These are the best remaining timing
    candidate; no rkof sender was found.
  - The scan schedule runs on a separate controller core.
  - Decision: measure timing over RF (continuous ≥15 s receive per tune
    position), not by more static work. Bodies of the
  run-1 0x09/0x17 were not captured; run 2 used `--dump-opcodes` but they
  did not recur. Captures: `captures/pro3-aap/start5g-*.json` (local).

### ULLA link key resolved (binary-level; Ghidra 12.2 headless + capstone)

- **The 5 GHz link is keyed by a 16-byte key that the source host generates
  with `arc4random_buf`** (bluetoothd `0x1002d9e9c`, `0x1002d9ff4`,
  `0x1002da2f4` → setter `0x1005e9f10`, ULLAClient `+0x271`). It travels to
  the buds in **AAP opcode 0x25 "start 5G scan"** (builder `0x1000cb28c`,
  body `25 00 | addr[6] | allowedBands | 1<<band | key[16]`), and to Durant
  in UHI "Create 5G connection" (`0x1005e750c`). Once persisted in the Magic
  Pairing record (`0x1005657c0`, flag `+0x281`), 0x25 carries zeros.
  It is neither the BR/EDR pairing key nor an Apple credential.
- Pro 3 9B47 rkof AAP dispatcher `0x79228` (TBH `0x792be`). The 0x25 case
  at `0x79730` reads addr/2 bytes/16-byte key → ops `+0x80` = `0xe3324`,
  which copies the key and posts it to a task. No certificate, signature or
  MAC check in that path.
- ACIB `btak`/`btdk` uses are the standard SC h3/h4 (`0x24cec`). Still open:
  how ACIB turns the 16-byte key into the CCM key (a KDF with public
  inputs, or a hidden device secret).
- visionOS has no AAP 0x36 builder; 0x25 is its 5 GHz entry. Pro 3 handles
  both.
- Wi-Fi radios: Nexmon (BCM43455c0) can transmit arbitrary 5 GHz IQ but has
  no RX path or slot timing. The cheapest bidirectional option is an
  AD9361-class FPGA board. Pro 3 FCC filings include NB UNII **5 GHz**
  reports, so 6 GHz coverage is not mandatory. Details:
  `research/UHI-ARCHITECTURE.md` §3.1, §4.1.
- Tooling: Ghidra 12.2 (SHA-256 `2c2cd776…be67` verified) at
  `%USERPROFILE%\tools\ghidra_12.2_PUBLIC`, using the system JDK 21.
  Projects live in scratch `vpwork/gh/proj` (acib_durant, acib_pro3,
  rkof_pro3). Script: `development/ULLA/ghidra/XrefDecomp.java`.
  `uhi_model.Start5GScan` with tests: 10 passed.

### UHI, Durant, silicon and security (binary-level; full write-up in `research/UHI-ARCHITECTURE.md`)

- Durant = `com.apple.driver.AppleSPUDurant`, an RTKitOS client chip on the
  R1 AOP, with its own ChipID/ECID, ROM boot nonce, two-stage RTKitROM →
  RTKitOS download and Img4 identity `AudioAP1`. Its firmware
  (`n301aw3btulla`) is an AirPods-class SoC image (rkos, apmu, acib, phyb,
  sbd1, btpw) with "H2" markers and no Broadcom strings. The ordinary
  radio is Broadcom BCM4387 (PCIe). `n301abora` is the R1 bundle.
- UHI header word `OID[9:0] | GID[13:10] | 0x4000`, multipart flag bits
  16–18, max 0x554 bytes, 44-byte parts (libULLAConcierge `0x2b68b99fc`).
  Valid event types (`0x2b68bdbcc`): 0x103, 0x203, 0x303, 0x8000, 0x8002,
  0x8100, 0x8102, 0x8201, 0x8202, 0x8400, 0x8502, plus 0xfff03.
- ULLA Manager name table `bluetoothd 0xbc1450` (21 messages, 0 = Session
  Start … 20 = Source Overrun). AACP-over-UHI handler `0x1002f64b4`:
  `[u16 AAP opcode][6-byte peer][args]`, opcodes 0x02 0x04 0x06 0x08 0x09
  0x0e 0x13 0x16 0x17 0x19 0x21 0x23 0x24 0x31. ULLA start routine around
  `0x1005e6900–0x1005e6d50` (calls into the "No target mac address" path).
- Security split: Img4 personalisation and the SIK public-key/blob exchange
  (`_aks_sik_attest`) are host↔Durant. No SIK reference was found in AACP or
  in Pro 3 firmware. Pro 3 RKOF contains an accessory CA store including
  "Apple Accessory Host Attestation Authority" plus RTKit PKA/ECDH, with no
  link to ULLA found. Session start is unauthenticated at the AAP level
  ([hw] here and in ranaaditya's measurements). **The ULLA air-key derivation
  is the open gate for any third-party transmitter.**
- Commodity BT controllers cannot reproduce ULLA; Durant is unobtainable
  as a usable part. An SDR is the only third-party radio path.
- New: `development/ULLA/uhi_model.py` (framing/tables, tests
  `tests/test_uhi_model.py`), `development/ULLA/macho_xref.py` (ADRP/ADD
  string xref + capstone listing). Tests: 9 passed (uhi, probe, sdr) under
  `uv run --python 3.12 --with pytest`.

### HCI trace of the Pro 3 start (verified hardware, Windows inbox ETW)

- `development/ULLA/Capture-BthHci.ps1` (elevated) records the BthPort
  `HCIRAW|HCI|L2CAP` keywords (`0xE000000000000000`) plus BTHUSB around the
  probe. Event 402 carries raw HCI (`BIP_Type` 1 cmd, 2 event, 3 ACL in,
  4 ACL out). Output: `captures/pro3-aap/hci-20261210-210743/` (ETL holds
  addresses: local only, never publish).

| Run | `0x36` out | Inbound ACL after send | First HCI Flush Occurred (`0x11`) | Disconnection Complete |
| --- | --- | --- | --- | --- |
| run1, then `0x3C` at +3.0 s | yes | one frame at +0.025 s (opcode `0x52`) | +4.329 s (851 flushes) | +25.993 s, reason `0x08` |
| run2, no `0x3C` | yes | none | +4.317 s (826 flushes) | +25.977 s, reason `0x08` |

- **The OS is ruled out**: no `0x37` frame reached the host controller in
  either run, so nothing was dropped by bthport, the driver or the daemon.
- **`0x3C` is ruled out** as the cause; `0x36` alone suffices.
- About 4.3 s after `0x36`, the controller starts flushing every outbound
  ACL packet (the A2DP stream), i.e. the earbuds stop acknowledging the
  ordinary BR/EDR link. Reason `0x08` is Connection Timeout; with a 20 s
  supervision timeout, the last baseband contact was ~6 s after the send.
- Interpretation (hypothesis, consistent with the Pro 3 RKOF replay's
  flow-off path and 700 × 10 ms timer): stock Pro 3 9B47 does not wait
  passively the way the fork reported for Pro 2 9A348/Linux (150 s on an
  idle channel). It proceeds toward the switch, leaves the BR/EDR schedule
  within ~4–6 s, and the link dies because the source controller never runs
  the LMP `0x73`/`0x74` exchange. The user heard ANC switch off during these
  runs, consistent with the earbuds leaving the normal link. Not yet known:
  whether a `0x37` is suppressed by design on Pro 3 or queued behind the
  flow-off.

## December 10, 2026 · Windows and stock AirPods Pro 3

The active objective is verified playback of a 48 kHz stereo PCM file from Windows.
Previous Max 2 findings are historical. The updater ran during this session and
exited. The original OpenULLA, OpenULLA fork, and companion refs were unchanged.

### Companion repository

- Audited MIT-licensed `Colorfulshadow/airpods5-ulla-research` at
  `6deaf1f27d24dd775cdba771e42ff7cf4e823d48` (one public commit, one branch,
  no open or closed issues or pull requests at the check). Kept the upstream
  checkout intact. Reused its MMIO bench, WAV-to-bank converter, and receiver
  completion routine without copying them. The local additions use the Pro 3
  images, the full local downlink header model, and new differential probes.
- Re-ran its first-task MMIO check, full `stage2-protocol/firmware.py` report
  (five paired Classic cases, header gates, hop control and Lite branch), PHYB
  cross-references, six band-exchange cases and two diagnostic tests. These
  used the stock Pro 3 ACIB where the companion uses AirPods 5. The ACIB digest
  is identical. Re-ran its offline capture reader against the public summaries.
  The blanket protocol/AAP verifier also requires the original capture directory,
  so no all-checks comparison is claimed.
- Published hardware evidence from the companion shows Pi 4B raw custom
  **2.4 GHz BLE/GFSK calibration** decoded independently by AX200. Its
  **5 GHz HDR candidate** reached verified D11 RAM and a timed gate at
  5764/5765 MHz. The test lacks independent RF IQ of that candidate and a
  Pro 3 or AirPods 5 response after the switch. Keep the original candidate
  RRC, phase-table and mixed-prefix experiments as controls.
  [Companion repository](https://github.com/Colorfulshadow/airpods5-ulla-research/tree/6deaf1f)
  [Physical-layer report](https://github.com/Colorfulshadow/airpods5-ulla-research/blob/6deaf1f/post74-radio/stage2-protocol/README.md)
  [Timed Pi experiments](https://github.com/Colorfulshadow/airpods5-ulla-research/blob/6deaf1f/post74-radio/stage2-live/README.md)

### Pro 3 control path

- Live Windows SDP on the paired AirPods Pro 3 at 20:15 EST, with the cache
  flag clear, returned the AAP service UUID and PSM `0x1001` plus the ordinary
  Audio Sink PSM `0x0019`. Native Winsock connect-only attempts to `0x1001`
  and its standard SDP control `0x0001` both returned 10050 before sending
  application data. Successful remote SDP independently controls for wrong
  address or a completely unreachable earbud. The result localizes the current
  Winsock entry problem and says nothing about an AAP start response. The
  Intel proprietary opcode test was not repeated.
- Verified the stock Pro 3 9B47 RKOF `0x36` dispatcher at
  `0x792b4 → 0x79978`, single-byte mode parser `0x3ccea` and start handler
  `0x33e6c`. Classic (0) and Lite (1) each preserved the mode and address
  and produced event 3 in idle. Two busy states per mode selected internal
  status `0x198`. The `0x7ad7e..0x7ad8e` writer serialized both
  `0x37/status 0` and `0x37/status 0x1776`. Pro 3's local flow-off
  logic passes through `0x33608` before the timer call reached through
  `0x32654`, where `0x3266e` supplies 700 nominal 10 ms units.
  Replay stops before posting events to a live controller or making AAP sends.
  [Windows Bluetooth sockets](https://learn.microsoft.com/en-us/windows/win32/bluetooth/bluetooth-and-socket)
  [Windows L2CAP client driver path](https://learn.microsoft.com/en-us/windows-hardware/drivers/bluetooth/creating-a-l2cap-client-connection-to-a-remote-device)

### Source and receiver register differential

- Extracted the 24M372 Vision Pro PHYB at FTAB `0x1cf700` (74,144 bytes,
  SHA-256 `1aa3982191a8f27c2272a11f1cbd358f9d589185fe7960418f7fe0720e89c7ad`)
  and RTKit at `0xb0` (827,456 bytes, SHA-256
  `7e756884c523a827887cbd1251488a1255e04181ff2d9d1b0cc4cb1a775e2a0f`)
  by byte range from the same IPSW. The stock Pro 3 PHYB digest is recorded
  in the initial session below.
- Independently varied all 32 bits, zero, all ones, and one mixed value at
  `0x4d154038` for selectors 6, 9, 10 on both ACIB images
  (`24M372+0x972f0`, `9B47+0x976bc`). Across **210** executions,
  one MMIO destination varied, `0x52614024`. Modes 6 and 10 preserve the
  complete word. Mode 9 preserves bits 0–28 and forces bits 29–31 to 5.
  At band slot 2/index 40 the mode-9 and mode-10 RX task's `0x5261400c`
  value is `0x30002800`, and `0x52614010` is 0 and 1 respectively.
  Mode 6 instead writes `0x04002800` and sets the low two bits of
  `0x520e4a48` to 1, with argument field `0x5261401c=2`. These are
  exact register inputs. Their modulation semantics are unconfirmed.
- Both PHYBs set `0x4d154038` bit 25 and insert a caller bit at bit 26
  (`24M372+0x3654`, `9B47+0x3658`). In the temporary setup at
  `24M372+0x161e` / `9B47+0x1622`, PHYB saves `0x4d154008`
  to `0x4d28a98c`, replaces bits 19–21 and optionally sets bits 0–6 to
  `(input−3) mod 128`. The enabled branch clears and sets bit 24 of the
  shared `+0x38` word. Teardown at `0x1a54` / `0x1a58` restores
  the saved `+0x08`. Tested both enable states with four input values on
  each build, as well as the separate bit-26 setter and restore. The
  low-seven-bit field is a candidate control input with unknown meaning.
  The Vision PHYB mailbox at 0x524 reaches this temporary setup through
  0x652 and 0x9d6. Both callers invoke 0x1120 before restoring at
  0x68c or 0x9e8. Its inner routine at 0xd7c sets the same seven bits
  from an input list plus an offset and pulses the same strobe at
  0xdc2–0xdde. This repeated scan with save/restore provides no evidence
  that the field is the Classic HDR whitening seed. No direct
  PHYB access to the two ACIB queue/task base literals was found.
- Pro 3 certification independently measures 2.27 MHz occupied bandwidth
  for HDR4 and 4.51–4.57 MHz for HDR8 at 6 GHz. The exhibit lists GFSK and
  pi/4-DQPSK. Nothing in the measured spectra or controller-register
  operations supplies symbol ordering, the CRC/whitening equations, or
  samples after the hardware DMA processing stage.
  [Pro 3 A3064 conducted 6 GHz test, table 7-2](https://device.report/m/2b4eec4aedf891c2d8191968e687803bb211b9cfa0ee1eb13e39a6fb668debe2)

### PCM pipeline

An offline run of 48,001 stereo S16LE frames generated on Windows staged into
801 Classic source blocks. The independently rebuilt two-plane WAV digest was
`6fcb6fda1ccbff50007986becf083d74df3133e3d0513ddac4a0b327b3602f1f`.
Stock 9B47 ACIB generated each receive header at `0xdad34` after injected
two-plane completion, and stock Pro 3 SBD1 `0xa186c` decoded both channels
using the relocated selector at `0xa1114`. All **96,002** input samples
plus 118 zero pad samples matched. This is an offline path across the
source DMA and receiver digital boundary. A steady live link, the radio
transform, and Windows playback have yet to be observed.

### Hardware decision for Pro 3

- **Cheapest known control and RF experiment.** Borrow a Pi 4B for the
  companion's known Classic control-path implementation and bring a receiver
  that records raw IQ independently of the Pi. The stock Intel Bluetooth
  result remains the baseline. Windows' BE200 is enumerated, with no known
  raw-IQ or timed narrowband waveform interface in the tested stack. The
  existing paired target successful SDP means a new radio is unnecessary
  just to locate the control service.
- **Cheaper programmable 5 GHz SDR.** A seller listed the AD9361 PlutoSky R2
  at US$207 plus US$25 shown shipping. Manufacturer documentation distinguishes
  the genuine AD9361 SKU from the AD9363 variant's extended tuning.
  The AD9361 supports hardware fast-lock profile selection. The board's
  stock streaming stack has no demonstrated ULLA-grade hardware timestamps,
  tuning/turnaround budget, or slot transmit path. Validate that exact
  FPGA/driver combination with cabled calibration before treating it as a
  transceiver candidate. A supported bladeRF remains a separate option when
  existing timed TX/RX APIs are required. Both have a 6 GHz ceiling, below
  Pro 3's filed 6108–6420 MHz band.
  [PlutoSky R2 SKU manual](https://blog.opensourcesdrlab.com/archives/plutosky-r2-user-manual)
  [AD9361 listing](https://www.ebay.com/itm/800387874126)
  [AD9361 timing controls](https://www.analog.com/media/en/technical-documentation/user-guides/AD9361_Reference_Manual_UG-570.pdf)
  [A3063 bands](https://fccid.io/BCGA3063)
- **Known-good signal and timing.** Borrow a Vision Pro with the same Pro 3
  target. Apple provides the positive-control wireless mode. Its diagnostic
  record could establish selected band, successful setup and media time markers.
  Time-correlated SDR IQ of a successful transition would additionally record
  the first TX/RX bursts and the preamble-to-header transition. A bare SDR
  without the reference host can calibrate a proposed transmitter but does not
  by itself identify Apple's waveform. The companion's N1 audit found the
  26A434 firmware lacked the dedicated ULLA command range despite HDR traffic
  elsewhere on macOS, so a used N1 Mac has no demonstrated substitute path.
  A loan or contributor recording is preferable to a purchase here.
  [Apple's supported wireless path](https://support.apple.com/en-nz/118295)
  [Apple sender audit](https://github.com/Colorfulshadow/airpods5-ulla-research/blob/6deaf1f/apple-re/macos-26a434-hrb-vs-ulla/REPORT.md)

### Reproduce this session

Install the dependencies from the initial session and retain the companion
checkout at the ref above. Use scratch paths outside Git.

```powershell
$root = Join-Path $env:TEMP 'ulla-companion-fixtures'
$vision = Join-Path $root 'work/vision'
$receiver = Join-Path $root 'work/receiver/assets/9B47'
New-Item -ItemType Directory -Force $vision,$receiver | Out-Null
$assets = Join-Path $env:TEMP 'airpods-ulla-assets'
python development/ULLA/firmware_inventory.py $assets
$pro = Join-Path $assets 'AirPods-Pro-3-9B47/FTAB'
foreach ($component in 'acib','phyb','rkos') {
    python development/ULLA/fetch_vision_acib.py (Join-Path $vision $component) --component $component
}
Copy-Item "$pro/acib.bin", "$pro/phyb.bin" $receiver
$env:ULLA_APPLE_FW_DIR = $root
python -B repos/airpods5-ulla-research/post74-radio/stage2-protocol/firmware.py
python -B development/ULLA/trace_phy_config.py $root
python -B development/ULLA/replay_pro3_aap.py "$pro/rkof.bin"
python -B development/ULLA/stage_pcm.py input.wav staged
python -B development/ULLA/replay_staged_pcm.py input.wav staged $root "$pro/sbd1.bin"
python -m pytest tests -q
```

Generate the exact one-second-plus-one-frame input with Python 3.12 by
writing 96,002 signed little-endian S16 values from
`random.Random(372).randint(-32768,32767)` into a 48 kHz stereo WAV.
Use a fresh staging directory. The live read-only SDP/connect check is
`python -B development/ULLA/windows_control_check.py` with the paired
BR/EDR address supplied in the local `ULLA_TEST_PEER` environment variable.

## December 10, 2026 · Initial session

Work took place in the existing project at OneDrive/Documents/AirPods-ULLA-Research.
The similarly named ChatGPT checkout was empty. Custom implementations are under
development/ and upstream checkouts retain their clean tracking branches.

### Upstream and evidence

- Original main was `1c4e29b820a5053b5c000c68abcb50097c7fd594`. The two earlier
  Colorfulshadow topics `evidence/airpods5-aap` (`db7d991`) and
  `docs/airpods5-classic-replay` (`f099706`) are merged as PRs 6 and 7.
  The fork's main and `pi/bcm4345c0-ulla-lmp` both pointed to
  `8b86cbcfa84f92ff974c5b51db19c7471e1130c8` (open PR 8).
  Both projects license their implementations under Apache-2.0. The project updater
  completed during development and a second remote-head check found the same commits.
  [Original issues](https://github.com/mstampfli/openulla/issues)
  [Original pull requests](https://github.com/mstampfli/openulla/pulls)
  [PR 8 and its evidence](https://github.com/mstampfli/openulla/pull/8)
- Issue 3 separates Apple's N1 HDR traffic and unsuccessful band requests from the Broadcom
  Mac's negative HCI traces in PR 4. Issue 5 and PR 6 record stock-controller control-path
  results on AirPods 5. PR 7 isolates the Classic setup word and scheduler inputs.
  PR 8 reports a patched Pi 4B reaching `0x7B`, `0x73 → 07 73` and `0x74` on
  AirPods 5 (9B47). After the switch instant, the Pi emitted ordinary BR/EDR POLL and
  received no target ULLA response. The Pi is a control-path prototype. The supplied
  `captures/` directory is empty. Per the contributor, their IQ artifacts are candidate
  simulations and Pi calibration recordings. The public refs contain evidence summaries
  and no working HDR4/HDR8 OTA IQ vectors.
  [Issue 3](https://github.com/mstampfli/openulla/issues/3)
  [Issue 5](https://github.com/mstampfli/openulla/issues/5)
  [Fork's Pi and State-0 evidence](https://github.com/Colorfulshadow/openulla/blob/8b86cbc/docs/pi-bcm4345c0-lmp.md)
- Reproduced 298 original tests, 306 fork tests and 35/35 original firmware claim groups.
  The exact original Pro 2 USB-C 9A348 ZIP hash is
  `a04ff3f0d74e47e4240fdf76eb5d01ee09f4ba0fb7d9bbd491430f020c1e9e68`, and UARP
  hash is `78171265810972c3c360691432b6a9a5a97fc5f41c331403d722cf8d7c840a5e`.
  [9A348 reference asset](https://applesn.info/firmware/bluetooth-headset-firmware/9A348/)

### Firmware comparison

Both local ZIPs passed ZIP CRC validation. The inventory indexes repeated top-level tags,
bounds nested FTAB parsing by the entry count at `+0x28`, records offsets relative to the
uncompressed UARP, and writes extracted binaries and per-component SHA-256 hashes to the
chosen scratch directory. The UARP header versions are both 9.1.47.0 (9B47).

| Asset | ZIP SHA-256 | UARP SHA-256 | Named payload records |
| --- | --- | --- | ---: |
| Max 2 | `58bf6c9727d1a74e720a40b63bd276de207b2b85a86a43e6a4709b47451e2599` | `7dfc77a20f840feeb11f1e8dc6cd745f2709f6b20f9bfe31e86f1f56bb444bde` | 54 |
| Pro 3 | `cbfe1a82638fbc9a52f0f054b730bbc158fcf10745a68cb0dc705622ed1e9b2a` | `816e1850d861bdad1d5cb063ca6d62ac2e17bb65b55cdef118807c3e3ac17190` | 62 |

| Component | Max 2 UARP offset | Pro 3 UARP offset | Evidence |
| --- | ---: | ---: | --- |
| ACIB | 7014394 | 8068697 | 1,066,208 bytes, identical by binary comparison and SHA-256 `c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047`. Same hash as fork's AirPods 5 sink. |
| PHYB | 8080602 | 9134905 | 74,240 bytes, identical by binary comparison and SHA-256 `ff091af4055ef1b8255aa53badb4923aa70d36baa2c27cff85a79573f63a8751`. |
| RKOF | 9663894 | 10796597 | Different binaries. An exact 48-row session transition graph match (state, event, both outcomes) uniquely identifies indices `0x1c452c` and `0x22b2bc` respectively, corresponding to `0x1be53c` on 9A348 Pro 2 USB-C. Handler addresses relocate. |
| SBD1 | 8154842 | 9209145 | Different binaries. Classic v1.1 type-3 receive routines at `0x9c410` and `0xa186c` respectively. DSP replay below. |
| TMAP | 14564410 | 17279221, 17348675 | Different NSKeyedArchiver telemetry schemas. The Max 2 table and Pro 3 second table both name HDR4/HDR8 TX-power and ULLA duration metrics. These fields do not identify a loaded radio configuration or confirm that counters were used. |

The matched RKOF handler for state 2/event 12 is at `0x26928` (Max 2) and
`0x33784` (Pro 3). Disassembly shows the same initial status, connection-state
checks and `0x705` dispatch structure, with relocated calls. ULLA DSP proxy source-file
literal references are at `0x118578`/`0x118614` and
`0x13b730`/`0x13b7cc` respectively. The idle/start handler at 0x26aa4 (Max 2) and 0x33904 (Pro 3) also passed
eight synthetic cases per model. Both returned 0x1776 before the AAP
send for transport state below 5. At states 5 and 6 they copied the
same six-byte peer address and selected manager mode 2 or 3 from the sibling
activity field before ACL lookup. The inputs that set this transport state
in live firmware remain to be traced. Product policy along the AAP entry path
and live regulatory provisioning remain unresolved. FCC filings for Max 2 identify
narrowband 5/6 GHz and Bluetooth HDR. Apple's documented Max 2 lossless path is USB-C.
Stock-firmware wireless ULLA is technically plausible, with no successful Max 2 negotiation
or RF session demonstrated here.
[Max 2 radio filing](https://fccid.io/BCG-A3454)
[Apple lossless support](https://support.apple.com/en-us/118295)

### Firmware execution and simulations

- Recovered just the M5 Vision Pro 24M372 controller FTAB using HTTP Range reads
  from the 12.9 GB IPSW. ACIB SHA-256
  `32373dd3e5984f218d1da537d4a43413853fc00f7782eb48aee34bc8c18a8b9d` matched
  the fork. Its original Unicorn verifier reproduced 384 setup words with seven
  rejected candidates.
- Independently executed the 24M372 template initializer (`0x989e8`) and trapped
  the first State-0 descriptor at `0x98b3a`. Both selector buffers matched.
  Selector 9's eight leading `6c` bytes are initialized in RAM by `0x98a20`,
  and its 24-byte suffix is copied from `0xf6f60`. Selector 10's 66-byte
  template starts at `0xf6f1e` in the image. Executed default duration arithmetic
  at `0x99300 → 0x97be0`. Selector 9 gives 233 µs empty and 1,297 µs for
  two 240-byte planes. Selector 10 gives 151 µs empty and 683 µs for the same
  two planes. These are computed controller durations. Replayed the first
  descriptor builder at 0x95614 as well. For selectors 9 and 10 it emits
  first words 0x020f0201 and 0x020f0421, respectively, with third word 0x20
  and the buffer translated by 0x7e61c. The descriptor flags have no verified
  RF interpretation yet.
- Recovered and replayed the full 17-byte downlink DMA header builder
  (source 0x98c68–0x98da0) beyond the original default case. All 256
  randomized initial headers matched, including populated option fields and
  reserved bits copied from the initial buffer. The same vectors also validated
  256 source-side auxiliary DMA blocks at 0x99f40 and 0x99fb0. The latter
  takes an explicit nonzero part via an offset argument. The nearby 0x99fc4
  is a dispatcher, with its next path selected by the header's segment bitmap.
- Executed shared 9B47 ACIB routines at `0x98498`, `0x9a30c`,
  `0x9a37c`, `0x9bd78` and `0x777e0`. All five 48-bit uplink
  templates, 256 32-byte CCM-shaped auxiliary DMA inputs and 1,280 seeded hop
  PRNG draws matched the fork's reference model. The tests exercised both
  uplink prefixes, all eight auxiliary part values and randomized address/clock
  seeds. They do not exercise key setup, MAC generation, channel scheduling or
  the physical switch.
- Executed each target model's own SBD1 receiver and the AirPods 5 control.
  Each reconstructed 30,720 signed 20-bit values as exact normalized float32
  outputs across 256 type-3 blocks, both phase selections, and boundary values.
  The DSP reads one 32-bit word per 8-byte lane, with 480 bytes separating
  the stereo planes for the 60-pair fixture. The other word in each lane held
  a poison pattern. This is a post-radio local record and leaves RF packing open.
- Added a CPU-parallel candidate HDR4/HDR8 offline modem. It detects energy bursts,
  searches integer sample phases, bit order, and all 24 dibit mappings per rate,
  estimates frequency offset against a caller-supplied sync template, and accepts
  common complex and interleaved IQ formats. The waveform and CRC/whitening fixture
  are synthetic. One short 96-profile scan took about 35 ms on one worker and
  28 ms on four in a single timing run. GPU acceleration was not justified by
  the current dataset and workload.
  [Apple HDR patent application](https://patents.justia.com/patent/20190104424)

### Hardware strategy

- Lowest incremental cost is borrowing a Vision Pro and a wideband SDR and recording a
  successful Pro 3 handoff. Preserve HCI switch timing and timestamped pre/post IQ
  together. Borrowing a timestamped full-duplex bladeRF or USRP also avoids an early
  purchase for the transmitter experiment.
- Pi 4B starts at US$35 and can exercise setup with the fork's compatible controller
  revision. Its documented post-switch behavior rules it out as the sole radio
  for this implementation. The Intel 8087:0036 result with positive control remains
  the baseline. The Intel experiment was not repeated.
  [Raspberry Pi 4](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/)
  [Fork Pi measurements](https://github.com/Colorfulshadow/openulla/blob/8b86cbc/docs/pi-bcm4345c0-lmp.md)
- Vision Pro is the demonstrated Apple reference host. Existing Apple N1 Macs are worth
  checking only for independent host evidence. HDR capability and HRB switches do not
  establish ULLA access. A used Mac or commodity controller as the sole transmitter has
  no demonstrated path to a working session.
  [Apple Vision Pro lossless support](https://support.apple.com/en-us/118295)
  [OpenULLA N1 evidence](https://github.com/mstampfli/openulla/issues/3)
- For direct 5 GHz work, a borrowed or used HackRF One can be a fixed-channel capture
  and waveform source. HackRF Pro was listed at US$400 with half-duplex operation,
  up to 20 MS/s in the normal path and a specified upper operating frequency of 6 GHz.
  A bladeRF 2.0 micro xA4 was listed at US$540 and is the lower-cost option examined
  for both RX/TX and scheduled tuning on one board. Its direct RF range also ends
  at 6 GHz. Measure settling and turnaround on the chosen band before depending on
  its timestamped quick-retune API. USRP B210 is a practical borrowing option.
  None of these paths has been demonstrated to complete a ULLA transport.
  [HackRF Pro](https://www.sparkfun.com/hackrf-pro.html)
  [bladeRF xA4](https://www.nuand.com/product/bladeRF-xA4/)
  [bladeRF scheduled tuning](https://nuand.com/libbladeRF-doc/v2.6.0/group___f_n___s_c_h_e_d_u_l_e_d___t_u_n_i_n_g.html)
  [USRP B210](https://www.ettus.com/all-products/ub210-kit/)

### Reproduce on Windows

Run from the populated project root. Python 3.12 was used.

```powershell
python -m pip install numpy scipy pytest capstone unicorn==2.1.4
$assets = Join-Path $env:TEMP 'airpods-ulla-assets'
python development/ULLA/firmware_inventory.py $assets
$pro = Join-Path $assets 'AirPods-Pro-3-9B47/FTAB'
$max = Join-Path $assets 'AirPods-Max-2-9B47/FTAB'
python development/ULLA/replay_sink.py "$pro/acib.bin"
python development/ULLA/replay_session.py "$pro/rkof.bin" "$max/rkof.bin"
python development/ULLA/replay_dsp.py "$pro/sbd1.bin" "$max/sbd1.bin"
$vision = Join-Path $env:TEMP 'ulla-vision-acib.bin'
python development/ULLA/fetch_vision_acib.py $vision
python repos/openulla-colorfulshadow/tools/verify_vision_setup_word.py $vision
python development/ULLA/replay_source.py $vision
python -m pytest tests -q
```

For the 9A348 baseline, download the Pro 2 archive with SHA-256 starting `a04ff3f0`,
supply it as the third argument to `firmware_inventory.py`, and pass the extracted
ACIB, RKOF, CTAB, SBD1 and PHYB to the original `tools/verify_claims.py`. Pass the
resulting 9A348 RKOF as the first input to `compare_rkof.py`, followed by the Pro 3
and Max 2 RKOF files. Run `python -m pytest -q` from each upstream checkout to
reproduce the original suites.

```powershell
$iq = Join-Path $env:TEMP 'ulla-fixture.npy'
python development/SDR/iq.py generate $iq --rate 8 --payload 000102ff --offset-hz 45200 --fixture-seed 0x41
python development/SDR/iq.py analyze $iq --payload-bytes 4 --fixture-seed 0x41 --all-mappings --workers 4
```

The IQ format defaults to complex NumPy. Supply `--encoding cf32`, `sc16`, `cs8`
or `cu8` to analyze matching raw interleaved data. Generation can also write little-endian
`cf32`. Supply the sample rate in Hz, use `--rate 4` or `--rate 8` where the
sample rate supports only one integral symbol clock, and pass `--sync` as
known candidate template bytes. Leaving off `--payload-bytes` reports energy
bursts only. Continuous/high-duty recordings may need `--power-threshold`
because the default estimate uses the median block power. The generator
uses rectangular pulses and the detector assumes integer samples per symbol.


## 5 GHz detection options before any SDR purchase (desk research, 2026-12-11)

See UHI-ARCHITECTURE §4.2.
- **Intel BE200 and Broadcom:** no spectral or RX-IQ access, so they cannot
  detect non-Wi-Fi 5 GHz bursts.
- **ath9k AR92xx/AR93xx dual-band and ath10k:** debugfs spectral scan
  (Linux only) can detect active bursts above the trigger threshold. This is
  the cheapest first look, at about $20.
- **Cheapest AD936x board for sustained IQ plus later FPGA-timed TX/RX:**
  LibreSDR (Zynq-7020, AD9363 used as AD9361, gigabit Ethernet, about
  20 MS/s continuous, unofficial openwifi support, about $200).
  - AntSDR E310 is the officially supported alternative.
  - ADALM-Pluto is ruled out: USB 2.0 gives about 5 MS/s, and its Zynq-7010
    is too small.
- **Interpretation rule:** the buds' "5G scan" may be listen-only. A
  negative receive-only result is not evidence that ULLA is unsupported.
  No purchase has been made.

## 0x25 reply bodies (verified hardware, 2026-12-11 UTC)

Run with `ntpods_ulla_probe.py --start5g --observe 30 --dump-opcodes
0x09,0x17,0x25,0x52,0x04,0x2d`. Captures are local:
`captures/pro3-aap/start5g-dump-*.json`.

| Run (UTC) | Band | 0x25 echo | Other inbound in 30 s |
| --- | --- | --- | --- |
| 03:36:47 | 1 (UNII-1) | empty, +984 ms | none |
| ~03:38 | 2 (UNII-3) | empty, +1016 ms | none |

- 0x09 `0d03000000` (listening mode) and 0x04 (16 B) arrive at attach. They
  are cached state, not caused by 0x25.
- Across 4 runs, the 0x09+0x17 seen at +3.48 s in the first run has not
  reproduced. It is most likely unrelated (for example a listening-mode
  change).
- The link stayed up in both runs.
- Conclusion: the buds send **no scan result over AAP** within 30 s. This
  matches `0xe40bc`, which only echoes 0x25.
- Open question: on the Vision Pro, where does the "scan event" that
  triggers Create 5G Connection come from? If it comes from Durant's own
  5 GHz radio, the buds may transmit (advertise) during the scan, and an RF
  capture is meaningful. If it comes over AAP, or from a host-side timer,
  the buds may only listen.

## The host initiates the 5 GHz link (static, bluetoothd, 2026-12-11)

- `handleConnManagerEvent` `0x1005edadc` (posted via `0x1005e4130`
  "btConnectionManagerEvent" → `0x1005e41cc`).
- The event that leads to Create 5G Connection is UHI Connection Manager id
  **2, "Set Allowed Bands Complete"**: Durant's local acknowledgement, not a
  report from the buds.
- The full id → name table is in UHI-ARCHITECTURE §4.2.
- So the Vision Pro's radio initiates and the buds' "5G scan" listens.
- Consequences:
  - The Windows 0x25 runs (no initiator) are not expected to produce 5 GHz
    RF.
  - A third-party radio must transmit first.
  - Next static target: Durant ACIB's Create 5G Connection handling.

## Create 5G Connection = BR/EDR page directly in the 5 GHz band (static, 2026-12-11)

Traced from bluetoothd to Durant rkos to Durant ACIB (UHI-ARCHITECTURE
§4.3):
- UHI CM id 3 is {key, peer, profiles, band}. rkos `0x1b156` sets UBO mode 2
  with that band. rkos `0x20128` sends vendor HCI 0xFF7B
  `BT_VSC_UBO_CreateConnection`.
- ACIB `0x195ac` calls the standard Create_Connection page routine `0x55a28`.
  With mode 2, the page and the connection happen directly in the band.
- The buds' 0x25 handler stores the same `(band << 8) | 2`, so their scan is
  a 5 GHz page scan.
- Result: the host pages first. A third-party radio needs a BR/EDR-style
  page and slot engine at 5 GHz, in FPGA.
- Unknown: the UBO hop and channel mapping, the modulation of ID/FHS at
  5 GHz, and the page-scan timing.

## UBO channels and hopping (static, 2026-12-11; UHI-ARCHITECTURE §4.4)

- Per-band channels are 0…count−1 on 1 MHz steps (test sweep `0x92ad8`).
- Connection channel maps are multi-band: an 18-byte entry per band with a
  ≤128-bit bitmap (`0x60bd8`).
- Per-band counts are runtime-only; not found in ROM.
- GFSK/DQPSK/8DPSK/HDR4/HDR8 all have separate UBO power levels, so page
  ID/FHS in GFSK at 5 GHz is likely.
- The hop kernel was not found in software (likely a hardware hop engine).
  The page hop subset and order need a real-session capture.
- Channel range refinement [hyp, ±1 MHz]: US UNII-1 5157–5244 MHz,
  UNII-3 5731–5843 MHz.

## Page-scan access code, timing, key chain; page-probe toolkit (2026-12-11; UHI-ARCHITECTURE §4.5)

- **Access code [binary, emulated].** It is the standard Core 6.3.3.1 sync
  word, built from a 24-bit LAP only.
  - ACIB generator: Pro 3 `0xe0f64`, Durant `0xe0b90`.
  - Unicorn emulation matches the spec for every tested LAP.
  - Durant pages the buds' classic BD_ADDR.
  - The buds' correlator uses the own-address global `0x10006a50` plus GIAC.
- **UBO page scan [binary]:** 0xFF7E interval 0x800 / window 0x12
  (1.28 s / 11.25 ms), rkof `0x5d926`.
- **Key [binary].** The 0x25 key is stored as a type-4 link key for the 0x25
  address in the buds' normal link-key DB (`0xa2724` → `0x20061634`).
  - The ACIB packet cipher uses the BR/EDR AES-CCM B0 format (flags 0x49).
  - The residual "hidden secret" risk is reduced to "which standard LMP KDF
    is negotiated".
- **Buds' outgoing connections** always go through 0xFF7B with the band
  global that 0x25 sets (`0x5fb60`). This led to the reconnect test (NEXT
  item 7).
- **New code:**
  - `development/ULLA/page_probe.py`, `tests/test_page_probe.py` (7 tests).
    Full suite: 24 passed (`uv run --python 3.12 --with pytest --with numpy
    --with scipy --with capstone --with unicorn==2.1.4 python -m pytest tests
    -q -p no:faulthandler`).
  - `development/ULLA/Set-BluetoothRadio.ps1` (WinRT radio Off/On/Query).
  - `development/ULLA/reconnect_test.py` (radio cycle, then reconnect timing,
    with and without 0x25).
- **Detector:**
  - Coherent: 100 % at 0 dB SNR (1 MHz).
  - FM-discriminator: needs about +9 dB.
  - Noise-only maximum score: 0.42 (threshold 0.5).

## Reconnect test, run 1 (hardware, 2026-12-11 04:09Z): aborted, driver wedged

- The baseline radio cycle (WinRT Off/On) got no reconnect in 120 s.
  - Windows does not auto-reconnect a headset after a radio cycle.
  - The NTPods AAP devnode went `CM_PROB_DRIVER_FAILED_PRIOR_UNLOAD`, then
    `CM_PROB_NEED_RESTART` (problem 14). NTPods' fixer and a daemon restart
    (`find_airpods: mac=0x0`) could not recover it; a reboot is needed.
  - The same driver state also occurred at 02:58Z, before any 0x25, so this
    is an NTPods driver issue and not ULLA-related.
- [hw] An uncached WinRT SDP query paged the Pro 3 at 2.4 GHz (5.1 s)
  about 35 min after two 0x25 runs. 2.4 GHz page scan was therefore still
  active, or teardown had already run.
- [hw] KS `ONESHOT_RECONNECT` (`Invoke-BtAudioReconnect.ps1`) brought
  Windows audio back within 8 s.
- `reconnect_test.py` now uses a profile-level disconnect/reconnect by
  default. The radio method is documented as unsafe with this driver.
- No 0x25 was sent in this run.

## Reconnect test, run 2 (hardware, 2026-12-11 15:28Z, after reboot)

- The driver recovered after the reboot (problem 0) and the daemon
  connected.
- A profile-level disconnect (daemon `disconnect` plus KS one-shot) does not
  drop the ACL; WinRT showed Connected for over 54 s. It is not usable for a
  paging test.
- Case-lid cycles, with the buds reconnecting on their own (log
  `captures/pro3-aap/case-reconnect-20261211-1528.jsonl`, local):
  - Baseline: drop 15:29:29Z, ACL 15:29:41 (+12 s), AAP +16 s.
  - 0x25 UNII-1 accepted at 15:30:09Z (empty echo +204 ms), then drop
    15:30:44, ACL 15:31:00 (+16 s), AAP +17 s.
- Conclusion [hw]: after 0x25 the buds still reconnect normally via the case.
  The case likely triggers teardown, so this says nothing about 5 GHz paging.
  0x25 leaves no persistent harm.
- New tools: `link_monitor.py`. `Invoke-BtPage.ps1 -StatusOnly`.

## HCI trace of case-lid reconnects (hardware, 2026-12-11 15:44–15:50Z)

Elevated BthPort HCIRAW trace (`Capture-ReconnectHci.ps1`), decoded with
`hci_trace.py`; ETL kept local in `captures/pro3-aap/hci-reconnect-*`.

| Cycle | Drop (reason) | Windows Create_Connection | Connection_Complete (page time) | Auth | Encryption |
|---|---|---|---|---|---|
| Baseline | 15:45:01.6 (0x13, remote terminated) | +4.95 s | +1.79 s | link key OK | AES-CCM |
| After 0x25 UNII-1 (accepted 15:45:29, address local, msb) | 15:47:04.6 (0x13) | +4.66 s | +4.02 s | link key OK | AES-CCM |

- [hw] On reconnect the earbuds do not page Windows: there is no incoming
  Connection_Request. Windows pages them (Create_Connection) about 5 s
  after the drop, so the buds' outgoing UBO page path `0x5fb60` is not
  exercised by this test.
- [hw] After 0x25, Windows' 2.4 GHz page still succeeds. Page time was
  4.0 s against 1.8 s at baseline (one sample each; R1 page scan allows up
  to 1.28 s). This could be noise or shared 2.4/5 GHz scanning; it needs
  repeats.
- [hw] After 0x25 with `--address local --address-order msb`, Windows'
  stored link key still authenticates. The 0x25 entry did not replace the
  Windows pairing key. Either the buds read the address in the other byte
  order (stored under a non-matching address), or the entry is kept
  separately.
- [hw] The Windows–Pro 3 link is BR/EDR Secure Connections (AES-CCM).
  This also appears in the 2026-12-10 trace. A link key installed by 0x25
  would use the SC key derivation (h3) on the UBO link.
- New: `development/ULLA/hci_trace.py`, `Capture-ReconnectHci.ps1`.

## 0x25 address byte-order test (hardware, 2026-12-11 15:52Z)

- 0x25 `--address local --address-order lsb --band 1` was accepted (empty
  echo at +78 ms).
- Case cycle, traced (`captures/pro3-aap/hci-reconnect-20261211-105138`,
  local):
  - The first Windows page to the Pro 3 timed out (0x04, 5.1 s); the second
    connected in 0.48 s.
  - Authentication succeeded and encryption was AES-CCM; no re-pair needed.
  - Windows also paged the user's other AirPods Pro and was rejected (0x0D);
    unrelated.
- Result [hw]: with this PC's address in **either** byte order, 0x25 does
  not replace the key Windows authenticates with.
- Static re-read: the 0x25 key goes to a separate per-peer record (device
  DB record type 1, type byte 4/0xF0; `0xa2a30`, `0xa2bde`).
  - The earlier statement "same store as normal pairing" is withdrawn.
  - The key still feeds the standard SC/AES-CCM machinery as a link key for
    the 5 GHz connection [hyp].
- Byte order is unresolved; this test cannot decide it.
- Page times in lid cycles depend on when the lid is opened and are not
  usable as evidence.

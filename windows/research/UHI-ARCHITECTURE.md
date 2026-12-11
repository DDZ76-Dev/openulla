# Vision Pro ULLA source stack: UHI, Durant, security, and a Windows path

Build: visionOS 27.0.1 (24M372), Apple Vision Pro M5 (N301a). IPSW SHA-256
`e2813de149090758f1e43e0e8d4d510dd0c0c75ac9d844ee0d14e3828ce578ff`.
Evidence classes follow AGENTS.md: **[bin]** binary-level (strings, symbols,
disassembly at a stated address), **[hw]** verified on hardware, **[hyp]**
hypothesis. No firmware or disassembly listings are reproduced beyond what is
needed to cite an address.

## 1. Layer map

```
 Core Audio ─ BTAudioHALPlugin / bluetoothaudiod          (PCM, BTAudioMsgIdUlla*)
       │
 bluetoothd ─ Server/ulla/ULLAClient.mm                   (session policy, BSP, AACP)
       │   ├─ BCM4387 (Broadcom, PCIe, HCI)  ← ordinary 2.4 GHz link + AACP "Legacy"
       │   └─ libULLAConcierge.dylib  (UHI client, ObjC)  ← AACP "UHI" transport
       │          │ IOKit user client "com.apple.aop.durant.user-client"
 kernel ─ AppleSPUDurant.kext (SPU/AOP RTKitOS client driver)
       │          │ SPU mailbox packets, GPIO power/reset sequences
 R1 AOP  (n301abora: AppleBoraAOP)
       │
 Durant chip  ─ firmware n301aw3btulla/ftab.bin:
                rkos (RTKit) · apmu · acib (BT controller) · phyb (PHY)
                sbd1 (audio DSP) · btpw (power table)
       │  5 GHz (UNII) radio
 AirPods (H2-class sink: acib/phyb/sbd1/rkof)
```

- [bin] `com.apple.driver.AppleSPUDurant` (AppleSPUKext,
  `AppleSPURTKitOSClientDrivers/Durant`) powers the chip with GPIO sequences
  (`sequence-power_on/off`, `sequence-reset`), generates a ROM boot nonce,
  downloads firmware in two stages (`RTKitROM` then `RTKitOS`), and handles
  BTC crash logs. It publishes `ChipID` and `ECID` and checks `chipID == kDurantChipID`.
- [bin] The Durant firmware is a complete AirPods-class audio SoC image:
  `acib` 1,065,184 B, `phyb` 74,144 B, `sbd1` 1,280,992 B, `rkos` 827,456 B,
  `apmu`, `btpw`. "H2" appears 30× in acib and 83× in sbd1; no Broadcom,
  Cypress or Infineon strings in acib/phyb/sbd1 (one incidental "cypress"
  match in rkos).
- [bin] The phone-class Bluetooth/Wi-Fi radio is Broadcom **BCM4387**
  (`/usr/share/firmware/bluetooth/BCM4387C3_*_PCIE_MacadamiaA_*`).
  `n301abora` is the **R1** firmware bundle (iBoot, ISP, display, audio, AOP).

## 2. UHI

### 2.1 Framing (libULLAConcierge)

- [bin] `-[UHICommand initCommand:withOID:andGID:]` (`0x2b68b99fc`):
  header word = `(OID & 0x3ff) | (GID & 0xf) << 10 | 0x4000`, with bits
  16–18 set to `1` for multi-part. Maximum command length `0x554` (1,364)
  bytes ("command length %lu is greater than UHI command max %lu").
  Payloads of 45 bytes or more are split into parts of 44 bytes
  (division by 44 via magic `0x2e8ba2e8ba2e8ba3`). Each part goes out as
  header + ≤44 bytes; `_currentPart`/`_numParts` track progress.
- [bin] `-[UHIEvent _getEventTypeWith:andGID:]` (`0x2b68bdbcc`): event type =
  `(a << 8) | b` and accepted only for `0x103, 0x203, 0x303, 0x8000,
  0x8002, 0x8100, 0x8102, 0x8201, 0x8202, 0x8400, 0x8502`; `(a ≥ 4, b = 3)`
  maps to `0xfff03`; anything else is invalid (`0xfffff`). Which of `a`/`b`
  is the GID still needs confirming. Events are coalesced from parts
  (`coalesceEvent:withSize:`).
- [bin] Event classes: CommandComplete, HCI, AACPManager, ConnectionManager,
  ULLAManager, SIKBlob, BlobDataDownload, InitDone, TimedSleep, Passthrough,
  MessageLoopback (`UHI*Event`; IDs logged as 5 hex digits).

### 2.2 Clients inside bluetoothd

- [bin] **ULLA Manager** name table at `bluetoothd 0xbc1450`, indices:
  0 Session Start, 1 Session Start Confirm, 2 Session End, 3 Session End
  Confirm, 4 Stream Start, 5 Stream Start Confirm, 6 Stream End, 7 Stream End
  Confirm, 8 Get Metrics, 9 Metrics Event, 10 Start Stats, 11 Retrieve Error
  and RSSI Stats, 12 Error and RSSI Stats Data, 13 Lite Transition, 14 Lite
  Transition Thresholds, 15 Source KPIs, 16 Stop Metrics Counters, 17
  Retrieve Stats, 18 Stats Data, 19 Source Underrun, 20 Source Overrun.
  The adjacent tables hold source/sink states (Disconnected, Need To Restart
  Ulla, Waiting To Start 5G, 5G Connecting, 5G Connection Ready, Ready To
  Start Session, Starting Session, In Session, Starting Stream, Streaming,
  Stopping Stream, Stopping Session, Logs Collection, Mode Switch), teardown
  reasons (LSTO, Source Disconnect, Underrun, Overrun, Buds Back In Case),
  chip faults (No Firmware, Crash, Reset, No Hardware, Bad Firmware Config),
  roles (Source, Primary Sink, Secondary Sink) and ear states.
- [bin] **Connection Manager** names (switch-coded, no table found): Set
  Allowed Bands(/Complete), Create 5G Connection, 5G Connection Complete,
  Disconnect Complete, Profile Bringup Complete, Change Connection Band, Band
  Change Event, Set Channel Classification, Get Channel Map, Channel Map
  Report, Send Country Code, Send SAR Mode, Set Band Edges, BSP Notify
  Channel Quality, BSP Band Switch Request/Reject, RTKit logging, Timestamp,
  Debug Request/Result.
- [bin] **AACP Manager**: `bluetoothd 0x1002f64b4` handles UHI type 1 as
  `[u16 AAP opcode][6-byte peer address][arguments]` and dispatches AAP
  opcodes 0x02, 0x04, 0x06, 0x08, 0x09, 0x0e, 0x13, 0x16, 0x17, 0x19, 0x21,
  0x23, 0x24, 0x31. Strings "Change AACP Transport Type to UHI/Legacy" and
  "Sending AACP manager message (0x%x) over UHI" show AAP moving onto the
  Durant link once the 2.4 GHz link is gone.

### 2.3 Source bring-up order (from log text; [hyp] for exact ordering)

1. Durant boot (personalised firmware), calibration, power table, MAC
   ("5G Address"), SIK public key → SIK blob.
2. Regulatory: UCM `RegulatoryInfoRequest` → country code + allowed bands
   (ISM 2.4, UNII-1, UNII-3, UNII-5A–5D; `regionCodes0x7512.plist`); UCM
   `SetFrequencyBandToUse` = 5G; WCM band-switch protocol (BSP) coexistence
   with Wi-Fi.
3. 2.4 GHz connection with AACP up; accessory allowed bands and country code
   sent over AACP ("send set country code message").
4. "Starting ULLA" (`0x1005e6900`). Guards, in order: "ULLA already
   started", "Device is not set", "waiting for system ready notification",
   "ULLA not allowed", "2.4G is not connected". Then: set country code, set
   band edges (AAP 0x54), log allowed bands, then AAP **0x25 start 5G scan**
   (address, allowed bands, band, key or zeros) with a 10 s (`0x2710`)
   response timer. Pending flag `+0x216` is set. On the scan event
   (`0x1005eddcc`) → UHI **Create 5G Connection** (key, peer, band) → 5G
   Connection Complete → Profile Bringup Complete.
5. "2.4 connection should be disconnected before starting a ULLA session".
6. Session Start → Session Start Confirm → Stream Start → Stream Start
   Confirm → "Publishing ULLA Audio Device".
7. Teardown: Stream End(/Confirm), Session End(/Confirm); fallback to A2DP
   shows "These AirPods are not optimized for Apple Vision Pro".

[hw] On Windows, AAP `0x36` to stock Pro 3 makes the buds stop
acknowledging the BR/EDR link after ~4.3 s and the host times out (HCI reason
0x08) at ~26 s. This fits step 4/5: the sink leaves 2.4 GHz to await a 5 GHz
connection that only a Durant-class source creates.

## 3. Security: local provisioning vs over-the-air

| Mechanism | Where | Gates a third-party source? |
| --- | --- | --- |
| Durant Img4 personalisation (`AudioAP1,Nonce`, `RestoreBootNonce`, ECID, board ID, epoch, security domain) | host ↔ Durant | No. It only binds Apple's firmware to Apple's chip. Prevents reusing a Durant *as a part* without Apple signing. |
| SIK (AppleKeyStore System Identity Key): "SiK PubKey command" → `UHISIKBlobEvent` → `_aks_sik_attest` | host ↔ Durant | [hyp] Local chip/host attestation. No AACP message or earbud string references SIK. |
| AAP service 4 open and `0x36` start | host ↔ buds over BR/EDR | No: ranaaditya measured unauthenticated success (Pro 2, Linux); Pro 3 on Windows proceeds to leave the link. [hw] |
| BR/EDR pairing link key, AES-CCM encryption on PSM 0x1001 | host ↔ buds | Satisfied by any paired host. |
| Accessory certificate store in buds (`Apple Accessory Host Attestation Authority`, Accessories CA, Provisioning CA) in Pro 3 RKOF | buds | [bin] present; not linked to the ULLA path by any evidence found. Must still be ruled out on the 5 GHz path. |
| ULLA link key (16 bytes) | host → buds in AAP `0x25`; host → Durant in UHI Create 5G Connection | **Host-generated random key** (see 3.1). Any paired host can generate and deliver one. Not the pairing key, not an Apple credential. [bin] |

### 3.1 ULLA link key: resolved statically (Ghidra 12.2 + capstone)

**The 5 GHz link uses an independently generated 128-bit key chosen by the
source host.** It is not derived from the BR/EDR pairing key and is not an
Apple hardware credential. The host delivers it to the earbuds inside AAP,
which itself runs over the ordinary encrypted, paired BR/EDR link.

Vision Pro `bluetoothd` (24M372):

- `ULLAClient` keeps a 16-byte "ULLA link key" at `+0x271` and a
  "persisted" flag at `+0x281`. Setter `0x1005e9f10`; hex formatter
  `0x1005e9f24` feeds XPC `kCBMsgArgUllaLinkKey` (`0x1004a85f8`).
- Three call sites (`0x1002d9ec0`, `0x1002da018`, `0x1002da318`) fill it with
  `arc4random_buf(16)` (stub `0x100908678`) and flag 0. They are gated on
  accessory feature `0x23` (`0x100537090`).
- One call site (`0x1005657c0`) installs a stored key with flag 1 inside
  "Magic pairing completed …". The key is kept with Apple's per-accessory
  Magic Pairing record (MagicAccKey/EncKey/IRK family).
- ULLA start (`0x1005e6bd4`) → `0x1002d6fe4` "Send start 5G scan message"
  → AACP builder `0x1000cb28c`: **AAP opcode 0x0025**, 26-byte body
  `25 00 | address[6] | allowedBands u8 | 1<<band u8 | key[16]`. If the flag
  at `+0x281` is set, the key field is **sixteen zero bytes**, i.e. "use
  the stored key". Only a freshly generated key travels over the air.
- On 5G scan completion (`0x1005eddd8`), the same key and the accessory
  address go to Durant via `0x1005e750c` "Create 5G connection, band=%d,
  address %s". The UHI body is `u16 id | key[16] | peer[6] | flags…`.

AirPods Pro 3 9B47 `rkof`:

- AAP service-4 dispatcher `0x79228` (TBH at `0x792be`, index =
  opcode − 1, 39 of 101 entries ignored, matching the fork's description
  of an older image). Opcode 0x25 has its own case at `0x79730`. It reads
  a 6-byte address, two bytes and **16 bytes** (`0x3cc1a`, length 0x10), then
  calls ops slot `+0x80`. The ops table at RAM `0x20070f44` is filled at
  `0xe29c6`, and slot `+0x80` = `0xe3324`.
- `0xe3324` finds the session for the address, copies the 16 key bytes into
  a new 16-byte buffer and posts a message to another task (`0x9d910`).
  Neither function does a signature, certificate, attestation or MAC check.
  The consuming task `0xe40bc` stores a non-zero key for the 0x25 address
  (`0xa2724`, type 4) without checking it, starts scan setup, and replies
  with an empty 0x25. A zero key requires a stored one (else assert
  `0x1cc820`); band bit 0 exits silently. [hw] Stock Pro 3 returned that
  empty 0x25 twice for random keys from Windows, and kept the link.

Controller images (Durant ACIB `32373dd3…`, Pro 3 ACIB `c40f76a9…`): the
`btak`/`btdk` constants sit in the standard Secure Connections `h3`
(`0x24cec`, AES-CMAC over link key ‖ "btak" ‖ addresses ‖ ACO), and
`acl_generate_link_key` (`0x27b68`) is the legacy E21/E22 combiner. These
are ordinary BR/EDR paths. How the 16-byte ULLA key becomes the CCM key of
the 32-byte auxiliary block (used directly or through a KDF with public
inputs such as addresses and clock) is **not yet traced**. Any such KDF can
only use the key plus values a third-party host also knows, unless a
hidden device secret is mixed in. That remains the one residual risk.

**Answer for a third-party transmitter:** the only secret it must hold is
the 16-byte key, and a host that has none generates it and sends it in AAP
`0x25`. A paired Windows host can do this over the NTPods AAP channel.
Nothing found requires Apple attestation, SIK, or iCloud Magic Pairing.
Unverified on hardware: whether stock Pro 3 accepts a fresh 0x25 key from a
host with no Magic Pairing record. An AAP `0x25` probe (no RF transmission
of our own) tests it, with the same ~30 s link-drop and ANC-off cost as the
`0x36` probes.

### 3.1a Bands and channels after 0x25

- Pro 3 rkof `0xe40bc` passes allowedBands to vendor HCI **0xFF79**
  (`0x30f0c`, OCF 0x379) and **0xFF7A** (`0x30de8`, OCF 0x37A). In Pro 3
  ACIB the key table is at `0xf1928` (446 halfwords, ordered by OCF & 0x3FF)
  and the handler table at `0xf1230`. FF79 → `0x193f4`: "set allowed bands"
  — rejects bit 3 (0x11), checks each link's band capability `+0x495` (0x91),
  applies via `0x4522c`. FF7A → `0x19528`: stores the mask at `+0x1b3` and
  rejects bit 3. Neighbours FF77–FF8E are handlers `0x192dd…0x19f9d`.
- **Band mask:** bit0 ISM 2.4, bit1 UNII-1, bit2 UNII-3, bit3 UNII-4 (never
  used), bits 4–7 UNII-5a–d. Evidence: bluetoothd band-index decoder
  `0x1005ede04` (bits 1, 2, 4–7 → index; bit 3 skipped), the ACIB rejecting
  bit 3, and the band names in `countryCodes*.plist`.
- **Channel edges** (`/Library/Application Support/BTServer/countryCodes0x2027.plist`,
  Pro 3 PID 0x2027; "Low/High Disabled" counted on a 1 MHz raster; ISM 2.4
  2/4 reproduces BR/EDR 2402–2479). US Pro 3 enables ISM, UNII-1 and UNII-3
  only (all UNII-5 = 255). Usable ranges: **UNII-1 5157–5245 MHz, UNII-3
  5731–5844 MHz**. GB enables UNII-5a–d (mapping 3) but not UNII-1. CA
  enables UNII-3 but not UNII-1. The source table `countryCodes0x7512.plist`
  for the US enables UNII-1/3 (mapping 1). `regionCodes0x7512.plist` holds
  per-region UNII-1/3/5 booleans.
- Our live 0x25 runs used band 1 (UNII-1), so the buds should have
  configured a UNII-1 scan (5157–5245 MHz).
- Scan timing: **not recoverable statically so far** (traced 2026-12-11).
  - rkof `0xa0fac` → object `0x200cdf08` (vtable `0x22f4e0`, slot `+0x10` =
    `0xa0e00`): stores a mode 0..5 at `+0x5c` and posts event 8 to an actor.
  - rkof `0xa0ca4` → object `0x200ce0c8` (vtable `0x22f4a8`, slot `+0x18` =
    `0xa0b94`): sets `+0x89` and posts event `0x104`.
  - Both are asynchronous events, with no interval constants in the
    wrappers.
  - ACIB applies the mask in `0x4522c`. It rebuilds per-band channel bitmaps
    (18 bytes per band) from a RAM band table at `0x10000640` (6-byte rows:
    byte 2 = channel count, bytes 4/5 = edge exclusions). That table is
    filled at runtime, and its row values match the countryCodes plist.
  - ACIB `0x22d00` sends the mask to the peer by LMP (opcode 0x7B or 0x7F,
    by role). The message also carries two u16 values at `+0x352`/`+0x354`,
    set by vendor HCI **0xFF3A** (handler `0x1c83c`: u8 → `+0x372`,
    u16 → `+0x352`, u16 → `+0x354`). No rkof sender for 0xFF3A was found.
    Those u16 values are the best remaining candidate for timing.
  - "Scan / Main / Secondary / PHY2G / PHY5G" in the ACIB watchdog strings
    are controller **cores**, not scan phases. The scan schedule runs on a
    core whose code was not identified in the readable images.
  - Conclusion: measure dwell, hop order and duty cycle with an RF capture
    instead of more static work.

### 3.2 Two AAP entry points

visionOS has **no 0x36 builder** among the AACP builders (0x01–0x64 found
in `0x1000c9xxx–0x1000d0xxx`; the 0x20–0x2d group is 0x20, 0x21, 0x22
"request case info", 0x24, 0x25 "start 5G scan", 0x26, 0x29, 0x2c, 0x2d
"Notify Connection update"; 0x54 is "set band edges"). Pro 3 handles both
0x25 (`0x79730`) and 0x36 (`0x79978`). 0x36/0x37 is the session protocol
measured on Pro 2 and Linux. 0x25 is the Vision Pro 5 GHz entry, and it
carries the key and band.

## 4. Can commodity radios reproduce it?

- Commodity BT controllers (Intel, Broadcom including BCM4387, Realtek):
  **no**. The PHY (HDR4/HDR8 at 5–6 GHz), the Apple LMP escape space and the
  timing live in Apple's Durant/H2 firmware; commodity firmware is signed
  and has no 5 GHz BT radio. Consistent with the Intel 8087:0036 baseline
  and ranaaditya §8.
- Durant itself: not obtainable or usable outside Apple personalisation.
- **SDR**: the cleanest third-party path. Must implement the sink-compatible
  PHY, the 5G connection procedure, ARQ timing (reserved slot plus up to 4
  retransmissions per the stats strings) and the CCM keyed by the 0x25 key.

### 4.1 Programmable Wi-Fi radios as an SDR alternative

Target waveform: narrowband GFSK / π/4-DQPSK, about 2.3 MHz (HDR4) and
4.5 MHz (HDR8) occupied, at 5 GHz UNII (Pro 3 FCC BCG-A3063 lists
"NB UNII 5GHz" and "NB UNII 6GHz" reports). So **5 GHz suffices** and
6 GHz is not required.

| Option | TX of arbitrary narrowband IQ | RX of the buds | Turnaround / timing | Verdict |
| --- | --- | --- | --- | --- |
| Nexmon SDR (Broadcom BCM43455c0, Raspberry Pi 3B+/4) | Yes: firmware patch plays int16 IQ from template RAM on 2.4/5 GHz channels | No published RX-IQ path; RX needs a new patch to the PHY sample-capture debug path | Playback started by ioctl from Linux (ms-scale), short buffers | TX-only stimulus generator. Not a link partner without on-chip ARM firmware that reacts within the slot. |
| OFDM-emulation (BlueFi/WEBee style) on any 802.11n/ac chip | Approximate GFSK by shaping OFDM subcarriers; demonstrated for BT at 2.4 GHz | No | Normal Wi-Fi frame timing (SIFS 16 µs, but no slot-accurate scheduling) | Too coarse for HDR DQPSK and ARQ timing. |
| Open-firmware Wi-Fi (ath9k/OpenFWWF-class, mt76 with closed firmware) | No raw IQ path | No | MAC-level only | Not viable. |
| Commodity Wi-Fi 6E (Intel AX210/BE200, MT7922) | No | No | No | Not viable (signed firmware, no IQ). |
| FPGA SDR in the "Wi-Fi radio" price class (AD9361/AD9363 Pluto-class, openwifi on Zynq + AD9361) | Yes | Yes | FPGA can run the slot engine; openwifi already does µs-scale 802.11 timing on AD9361 | **Best low-cost candidate.** Needs an HDL slot/ARQ engine, not a host loop. |

Minimum radio capabilities (from firmware + certification, to be confirmed
by capture): 5.15–5.85 GHz tuning; ≥5 MS/s complex TX and RX; GFSK and
π/4-DQPSK; deterministic TX after RX inside one slot with hardware
timestamps (µs-scale turnaround, which rules out USB-host-loop designs);
AES-CCM per packet; frequency hopping across the working channel map with
a settle time inside the guard interval.

Conclusion: an inexpensive Wi-Fi chip can serve as a **test transmitter**
(Nexmon), but not as a full link partner. The lowest-cost bidirectional
option is an AD9361-class FPGA board with the timing engine in HDL. Buy
nothing until (a) a 0x25 probe shows that stock Pro 3 accepts a third-party
key and (b) a receive-only capture establishes the buds' 5 GHz behaviour.

### 4.2 Detecting the buds' first 5 GHz activity (2026-12-11, desk research)

**Who transmits first: the host (static, bluetoothd, 2026-12-11).**
- The event that triggers "Create 5G Connection" is not a scan result from
  the buds.
- `handleConnManagerEvent` (`0x1005edadc`) is posted by the
  "btConnectionManagerEvent" entry (`0x1005e4130` → `0x1005e41cc`, a
  dispatch block). It switches on the UHI Connection Manager event id.
- Names come from formatter `0x1005e7bc8` (kind 1, jump table
  `0x1005e7d64`): 1 Set Allowed Bands, **2 Set Allowed Bands Complete**,
  3 Create 5G Connection, 4 5G Connection Complete, 5 Disconnect,
  6 Disconnect Complete, 7 Profile Bringup Complete, 8 Change Connection
  Band, 9 Band Change Event, 10 Set Channel Classification, 11 Get Channel
  Map, 12 Channel Map Report, 13 Send Country Code, 14 BSP Notify Channel
  Quality, 15 BSP Band Switch Request, 16 Send SAR Mode, 17 CLI, 18 Enable
  BTC RTKit Logging, 19 BSP Band Switch Reject, 20 Timestamp, 21 Enable HCI
  RTKit Logging, 22 Set Band Edges.
- Separately, the Session/Stream table at `0x100bc1450` (kind 2) holds
  21 names: Session Start, Session Start Confirm, Stream Start and so on.
- Event 2 (`0x1005eddcc`) calls Create 5G Connection (`0x1005e750c`).
  Event 4 logs "'Create 5G Connection' -> '5G Connection Complete': %llu ms".
- So the sequence is:
  1. AAP 0x25 makes the buds start a 5G scan.
  2. The host sends Set Allowed Bands to Durant.
  3. Durant replies Set Allowed Bands **Complete**, a local acknowledgement.
  4. The host sends Create 5G Connection (key and peer address) to Durant.
  5. Durant reports 5G Connection Complete.
- Nothing on the host waits to hear the buds before it initiates.
  Conclusion: **the host's radio initiates the 5 GHz link, and the buds'
  "scan" is the listening side** (static evidence; the buds' scan internals
  are not traced).
- Consequences:
  - Windows sending 0x25 with no 5 GHz initiator should produce no 5 GHz
    RF from the buds, so a receive-only negative is expected.
  - A third-party radio must play the **initiator** (transmit first), so
    receive-only work alone cannot progress past this point.
  - The initiator waveform and timing are in Durant's firmware (Create 5G
    Connection handling in `durant_acib`), or in a capture of a real
    Vision Pro + Pro 3 session.

**Passive vs active (earlier reasoning).** Nothing in the firmware shows the
buds transmitting after 0x25.
- The opcode is named "start 5G scan".
- On the Vision Pro, Durant receives "Create 5G Connection" only after the
  scan event. That suggests the host radio initiates the 5 GHz link [hyp].
- If the buds' scan is listen-only (receive or energy survey), then a
  Windows host that sends 0x25 but has no 5 GHz transmitter produces **no
  RF to detect**.
- Therefore a **negative receive-only capture after 0x25 is expected and
  proves nothing** about ULLA support on Pro 3. Only a positive detection
  is informative.
- Two things can show the scan without RF:
  - the AAP bodies the buds send after 0x25 (0x09, 0x17, 0x52; possibly
    scan results);
  - a positive control: a capture of a real Apple ULLA source with Pro 3.

**Commodity Wi-Fi cards as detectors:**

| Card | Spectral / IQ access | Can it see a ~2–5 MHz non-Wi-Fi burst at 5 GHz? |
| --- | --- | --- |
| Intel BE200 (installed) | None. iwlwifi offers only monitor mode, which decodes 802.11 frames. Windows exposes nothing. | No |
| Broadcom (Nexmon, BCM43455c0) | TX-only IQ (Nexmon SDR). CSI only from 802.11 frames. No public RX-IQ capture. | No |
| ath9k AR92xx/AR93xx dual-band (e.g. AR9380/AR9580 mini-PCIe; ath9k_htc AR7010+AR9280 USB; AR9271 is 2.4 GHz only) | Spectral scan via debugfs (`ATH9K_COMMON_SPECTRAL`). FFT reports when energy triggers, at (fft_period+1)×4 µs, over a 20/40 MHz window. Linux only. | **Yes, for active bursts above the threshold.** Gives coarse time and frequency, no demodulation. Needs one window per channel group. |
| ath10k QCA988x / QCA6174 / QCA9984 | Spectral scan via debugfs (experimental; bin-offset fixes per chip). Up to 80 MHz. Linux only. | Yes, for active bursts. Wider view per window. |
| ath11k | Spectral only on some chips (QCN9074 added 2021). Client chips unverified. | Unverified |

So a ~$15–25 dual-band ath9k card under a Linux live USB is the cheapest
way to answer "do the buds transmit anything at 5 GHz after 0x25?". WSL
cannot reach a PCIe Wi-Fi card, and its stock kernel lacks the module. A
negative ath9k result is weaker still than a negative SDR capture: events
below the trigger threshold, or outside the 20/40 MHz window, are missed.

**Cheapest AD936x SDR for sustained IQ plus later hardware-timed TX/RX:**

| Board | RF chip | Host link and sustained RX | FPGA timing / openwifi | Approx. price | Fit |
| --- | --- | --- | --- | --- | --- |
| ADALM-Pluto | AD9363 (spec 325 MHz–3.8 GHz, 20 MHz; 70 MHz–6 GHz / 56 MHz via the AD9364 setting) | USB 2.0: about 4–7 MS/s without drops | Zynq-7010; not an openwifi target | about $230–250 | Burst captures only. Too small for the TX engine. |
| **LibreSDR** (Pluto-class clone) | AD9363 configured as AD9361, 70 MHz–6 GHz, ≤61.44 MS/s | Gigabit Ethernet: about 20 MS/s continuous (27.5 MS/s reported overclocked); 1 GB DDR3 for 56 MHz bursts of a few seconds | Zynq-7020; openwifi lists it as **unofficial** | about $200–210 (one listing; check current price) | **Cheapest board meeting both goals** |
| AntSDR E200 / E310 (MicroPhase) | AD9361 or AD9363 variants | Gigabit Ethernet; UHD and libiio firmware | Zynq; **officially supported** by openwifi | Higher than LibreSDR; check current price | Safer choice if openwifi support matters |

Caveats:
- An AD9363 running at 5–6 GHz is outside its datasheet range. It works
  for detection, but sensitivity and TX performance there are unverified.
  An AD9361 board (E310 AD9361 variant) removes that risk.
- No board here streams all 88 MHz of UNII-1 continuously. The plan is
  continuous 20 MHz windows, or 56 MHz bursts into on-board DDR.

### 4.3 How Durant creates the 5 GHz link: a BR/EDR page directly in the UBO band (static, 2026-12-11)

Chain, from the Vision Pro down to Durant's controller:

1. **bluetoothd `0x1005e750c`** builds UHI Connection Manager id 3, "Create
   5G Connection":
   - u16 id = 3, at +0x00
   - key[16], at +0x02
   - peer address[6], at +0x12
   - u32 "profiles", at +0x18
   - u8 band, at +0x1c
   - It logs "Create 5G connection, band=%d, address %s". The rkos CLI
     mirrors it: `create_ubo_connection <address> <profiles> <band>`.
2. **Durant rkos** (Cortex-M RTKit image; log strings in the FTAB `_osl`
   blob). Connection Manager states are BOOT, IDLE, DISCONNECTED,
   CONNECTING, CONNECTED, DISCONNECTING. Events are PREPARE_CONNECTION,
   SET_ALLOWED_BANDS_COMPLETE, SET_CLASSIFICATION_BANDS_COMPLETE, CONNECT,
   CONNECT_COMPLETE, DISCONNECT, DISCONNECT_COMPLETE.
   - `0x1b156` stores `(band << 8) | 2` into the UBO config at
     `0x200b3850+0x7c`. So **connection_band_mode = 2** and band = message
     byte +0x1a (= UHI +0x1c).
   - `0x20128` sends vendor HCI **0xFC7B / 0xFF7B
     `BT_VSC_UBO_CreateConnection`** with 15 bytes: address,
     packet_type, page_scan_repetition_mode, reserved 0, clock_offset
     (with the 0x8000 valid flag), allow_role_switch (0 when mode = 2),
     connection_band_mode, band.
   - Its siblings are 0xFF79 `UBO_AllowedBands`, 0xFF7A
     `UBO_ClassificationBands`, `UBO_Control`, `UBO_Set_Band_Edges`, and
     `HDR_SetupSynchronousConnection`.
3. **Durant ACIB 0xFF7B handler `0x195ac`** (same table as Pro 3: keys
   `0xf1548`, handlers `0xf0e50`; the Pro 3 copy is `0x195a0`).
   - It validates: reserved byte = 0; mode < 3; mode 2 only with a feature
     bit; band ≠ 3 (UNII-4); band < 8 and allowed.
   - It then calls **`0x55a28`, the controller's ordinary HCI
     Create_Connection (page) routine**: connection alloc `0x5baa8`, packet
     type `^ 0x3306`, page_scan_repetition_mode, clock_offset.
   - `0x5b80c(conn, band, mode)` meanings:
     - mode 0: 2.4 GHz only.
     - mode 1: connect on 2.4 GHz with the band as the move target.
     - **mode 2: current and target band = `band` (mask `1 << band`), i.e.
       the page and the connection happen directly in the 5 GHz band.**
     - It also initialises a per-connection AFH-style channel map
       (`+0x400`, length `0x14f`).
4. **Sink side matches:** Pro 3 rkof `0xe40bc` (AAP 0x25) stores the same
   `band*0x100 + 2` (`0x7eeec`) before configuring its controller. The
   buds' "5G scan" is therefore a **page scan in band N, mode 2**.

Consequences:
- The first RF of a ULLA link is **Durant paging the buds in the chosen
  5 GHz band**. That means BR/EDR-style ID-packet page trains toward the
  buds' address, then the FHS/POLL handshake and the connection, then
  encryption with the 0x25 key (the CCM derivation is still the residual
  risk, §3.1).
- In a real Vision Pro session, a receive-only detector should see page
  trains in UNII-1 (band 1) or UNII-3 (band 2) right after "Create 5G
  Connection". Windows alone produces none.
- A third-party initiator must implement the **BR/EDR baseband page
  procedure** (access code from the buds' LAP, page hop sequence, 312.5 µs
  half-slot ID trains, FHS response within the next slot), but on
  Apple's 5 GHz UBO channel set. This is slot-exact bidirectional timing,
  so the TX engine must be in FPGA. A USB or host-loop SDR cannot do it.
- Still unknown, statically:
  - the UBO channel map and hop kernel per band (RAM band table `0x10000640`
    filled at runtime; row = channel count plus edge exclusions);
  - whether ID/FHS use basic-rate GFSK at 5 GHz;
  - the buds' page-scan window and interval.
  The next static target is Durant ACIB's page-hop frequency selection for
  `+0x49c` ≠ 0.

### 4.4 UBO channels, hopping and page modulation (static, 2026-12-11)

- **Channel model.** Each band k has a row in the RAM band table
  (`0x10000640`, 6 bytes per band). Byte 2 is the channel count, and bytes
  4–5 are low/high edge exclusions, set by `UBO_Set_Band_Edges`
  (Pro 3 handler `0x19f9c`; Durant `0x19fc4`, which validates
  low + high < count).
  - Channels are indexed 0…count−1 on a 1 MHz raster. Evidence: the PHY
    test sweep `0x92ad8` steps `(ch + step) mod count` for band ≠ 0, and
    uses mod 37 (LE) for band 0.
  - A connection's channel map is a **multi-band map** (`0x60bd8`,
    `0x609d4`): one 18-byte entry per band, holding band id, used-channel
    count and a 16-byte (≤128-channel) bitmap, with the band mask at `+0x48`
    and the total used count at `+0x49`.
  - `0x5b80c` initialises the connection's map for mode 2 with band
    `+0x49c`.
- **Counts are not in ROM.** No initialiser, scatter-load record or constant
  group (85/100/125) was found. They are written at runtime, probably from
  host configuration.
- [hyp] If counts are the regulatory band widths in 1 MHz steps (ISM
  2400–2484 → 85; UNII-1 5150–5249 → 100; UNII-3 5725–5849 → 125), the
  countryCodes "Low/High Disabled" values give:
  - ISM 2402–2480 (79 channels, the BR/EDR set, which supports this
    model);
  - US UNII-1 5157–5244 (88);
  - US UNII-3 5731–5843 (113).
  This is ±1 MHz of the §3.1a figures, and not verified.
- **Modulation.** Durant's
  `BT_VSC_OPCODE_UBO_READ_ENHANCED_TX_POWER` log reports separate
  `tx_pwr_lvl_{gfsk,dqpsk,8dpsk,hdr4,hdr8}_ubo` values. So basic-rate
  **GFSK** (the modulation of ID, FHS and POLL during paging), EDR and HDR
  all exist in the UBO bands. The page train is therefore most likely
  standard 1 Msym/s GFSK ID packets (68 µs) inside the 5 GHz band [hyp:
  strong].
- **Hop kernel: not located.**
  - No software BR/EDR hop-selection kernel (perm5/mod-79 style) was found
    among the 58 band-table users.
  - The software builds channel maps and counts. Frequency selection is
    most likely the baseband hardware's hop engine, programmed with the
    multi-band map [hyp].
  - The page-hop subset (BR/EDR uses a 32-channel train from the paged
    LAP) and the 5 GHz hop order must be learned from a real Vision Pro +
    Pro 3 capture, or from register-level tracing of the LC/PHY code.

### 4.5 Page-scan access code, scan timing and the key chain (static + emulation, 2026-12-11)

- **Access code [binary, emulated].** ACIB has exactly one sync-word
  generator: Pro 3 `0xe0f64`, Durant `0xe0b90`, both in the 9B47 builds.
  - Its literal pool holds the standard PN (`0x83848D96BBCC54FC`) and the
    BCH(64,30) generator.
  - Its only input is a 24-bit LAP. Barker bits a24..a29 = 001101 if a23 = 0,
    else 110010.
  - Unicorn emulation matches the Core-spec construction for 31 LAPs on
    Pro 3 and 7 on Durant (`page_probe.py verify`).
  - LAP 0 gives the well-known `0xb0000002c7820e7e`.
  - The 0x25 key never enters the access code.
- **Which LAP.**
  - Durant's UBO page (`0x55a28` from vendor 0xFF7B) copies the 6-byte
    address in the command into the connection and pages it the standard
    way. bluetoothd fills that address with the buds' classic BD_ADDR.
  - On the buds, `0xe1650` programs correlator slots 0–2 with the sync word
    of the own-address global `0x10006a50`, and slot 3 with GIAC.
- **Page-scan activity in UBO mode 2 [binary].** rkof `0x5d926` sends vendor
  0xFF7E (interval 0x800, window 0x12): 1.28 s / 11.25 ms (R1). ACIB
  validator `0x2050e`. A 16-channel page train (10 ms) fits in one window.
- **Key chain [binary].**
  - rkof `0xe40bc` → `0xa2724` stores (0x25 address, key, type 4) in the
    RAM key table `0x20061634` (CLI "link_key" dump `0xe7924`). It is
    persisted as device-DB record type 1 (`0xa2a30` → `0xa2fe0`; the
    lookup `0xa2bde` accepts type 0xF0 only).
  - [hw, 2026-12-11] 0x25 carrying this PC's address, in either byte
    order, did not disturb Windows' 2.4 GHz authentication. The ULLA key is
    kept apart from the normal pairing key.
  - The ACIB packet cipher `0x9a31c` builds AES-CCM B0 blocks with flags
    0x49 (Secure Connections BR/EDR format; nonce from payload counter and
    an 8-byte IV).
  - So the session key comes from the link key through standard LMP
    encryption setup. No device secret has been seen.
  - [hyp] Which KDF (h3/h4/h5 vs E1/E3) is negotiated must be seen on air.
    LMP is unencrypted until it is started.
- **Buds' own pages [binary, hyp for behaviour].**
  - The generic outgoing connection `0x5fb60` (from `0x60158`) always uses
    vendor 0xFF7B, with band mode and band from `0x20114208+6/7`.
  - Only the 0x25 handler (`0x7eeec`) sets that global. Teardown `0xd755c`
    and two session handlers clear it.
  - If it is still set when the buds reconnect, they may page at 5 GHz. A
    Windows reconnect test probes this (NEXT item 7).
- **Toolkit:** `development/ULLA/page_probe.py`:
  - Window plan, ID-train IQ, and coherent and fast ID detectors.
  - Detection is reliable at 0 dB SNR in 1 MHz with ±100 kHz CFO.
  - Tests: `tests/test_page_probe.py`.

## 5. Windows reimplementation (design)

Reimplement the **host side of UHI** on Windows and put a radio backend
behind it:

```
NTPods (UI, audio endpoint)
  └─ ULLA host service (port of ULLAClient state machine + BSP policy)
       ├─ AAP control: NTPods AAP driver (Legacy transport, works today) [hw]
       └─ IUllaRadio backend  ("UHI-equivalent")
            ├─ ReplayBackend   offline: existing ACIB/SBD1 Unicorn replays
            ├─ SdrBackend      bladeRF/USRP/Pluto: PHY + link layer in software
            └─ (Durant)        not available
```

The `IUllaRadio` operations mirror the Connection and ULLA Manager
vocabulary: `SetAllowedBands`, `SetCountryCode`, `Create5GConnection(peer)`,
`ChangeConnectionBand`, `SetChannelClassification`, `SessionStart(mode)`,
`StreamStart`, `SubmitAudio(planes)`, `StreamEnd`, `SessionEnd`, plus events
(ConnectionComplete, SessionStartConfirm, StreamStartConfirm, Underrun,
Overrun, LSTO, AACP relay). Audio enters as the staged two-plane PCM blocks
already validated offline (`stage_pcm.py`, 96,002/96,002 samples matched).
A reference encoding of the UHI framing and tables is in
`development/ULLA/uhi_model.py`.

## 6. Cheapest next hardware steps

0. **AAP `0x25` acceptance probe** (no new hardware, user present): send
   `Start5GScan(address, allowedBands, 1<<band, random key)` over the NTPods
   AAP pipe and record every AAP reply plus the HCI trace. A reply or state
   change other than silence or a drop shows the buds took a third-party key.
   Capture plan (receive only): after `--start5g --band 1`, record
   5157–5245 MHz (88 MHz). An AD9361 at 56 MHz needs two tunes, at
   ~5185 and ~5225 MHz. A 20 MHz HackRF-class receiver needs five, or a
   sweep. Repeat with `--band 2` for 5731–5844 MHz. Look for ~2.3 MHz
   (HDR4) or ~4.5 MHz (HDR8) bursts in the first seconds after the 0x25 echo.
   Because the timing is unknown, record continuously, without sweeping,
   for at least 15 s per tune position, starting before the 0x25 is sent.
   The host's scan timeout is 10 s. From the bursts, derive the dwell, hop
   order and duty cycle.
1. **Capture what the buds do after `0x36`/`0x25`** (no Vision Pro needed): the
   Windows probe makes stock Pro 3 leave 2.4 GHz on demand. A 5–6 GHz SDR
   receiver can then record whether they scan, advertise or listen
   on UNII channels, with an exact trigger. Any SDR with ≥6.4 GHz coverage
   or a UNII-1/3 subset (PlutoSky ~US$230; borrowed bladeRF/USRP). The buds
   may only listen, in which case the capture is a cheap null.
2. A borrowed Vision Pro capture remains the positive control for the
   source waveform and the 5G connection procedure.

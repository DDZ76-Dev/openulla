# Next ULLA research

Target stock AirPods Pro 3, with a Windows PCM file as the source. A successful
run requires the target's ULLA setup and stream readiness on one connection,
media progress during the test file, and evidence excluding A2DP fallback.
For a verified lossless claim, compare decoded digital samples or equivalent
packet-level integrity and receiver acceptance evidence against the source PCM.
Architecture and key findings: `research/UHI-ARCHITECTURE.md` (§3.1 key,
§4.1 radios, §4.5 page probe). Items 1–2 are now answered statically
(2026-12-11). The next decisive step needs either a user-present reconnect
test (item 7, no new hardware) or a TX/RX SDR (item 4).

1. **AAP 0x25 acceptance probe (user present, no new hardware).** Implemented:
   `ntpods_ulla_probe.py --start5g [--address local|zero|HEX]
   [--address-order msb|lsb] [--allowed-bands 0x07] [--band 1] --observe 40
   --out captures/pro3-aap/start5g-<stamp>.json`. It sends a fresh random key
   (never recorded) and logs every inbound opcode, including the 0x20–0x2F group,
   plus daemon state. The address order and band bits are hypotheses, so vary
   them across runs. Run under `Capture-BthHci.ps1`-style ETW tracing. Expected
   **Run on 2026-12-11:** the buds acknowledge 0x25 with an empty 0x25
   and keep the BR/EDR link (no drop, unlike 0x36). Firmware (`rkof 0xe40bc`)
   shows the empty echo is sent only on the accept path, after the key is stored
   and scan setup has run. There is no reject reply: band 0 is silent, and a
   zero key without a stored one asserts. **Never send a zero key.** Next:
   (a) bands done: band 1 → UNII-1 5157–5245 MHz, band 2 → UNII-3
   5731–5844 MHz (US). Timing was not resolvable statically (see
   UHI-ARCHITECTURE §3.1a). Measure it with a receive-only capture. Optional
   static lead: who sends vendor HCI 0xFF3A, and what its two u16 values
   mean; (b) capture the 0x09/0x17 bodies if
   they recur (`--dump-opcodes`);
   (c) superseded: after 0x25 the buds only page-scan, so a receive-only
   capture sees nothing (item 4).
   `ntpodsd` does not start on its own after login; start
   `C:\Program Files\NTPods\ntpodsd.exe` first.
2. **Key risk: largely resolved (static, 2026-12-11).** The 0x25 key is
   not sent to ACIB by a vendor command. rkof `0xe40bc` → `0xa2724` stores
   (0x25 address, key, type 4) in the buds' **BR/EDR link-key database**
   (`0x20061634`, 6 × 0x1c records, CLI dump "link_key" at `0xe7924`).
   It also persists the key as device-DB record type 1 (`0xa2a30` →
   `0xa2fe0`: address, key, type 4; `0xa2bde` returns only type 0xF0).
   **Correction (hw, 15:52Z):** 0x25 with this PC's address in both byte
   orders left Windows' 2.4 GHz authentication intact. So this is not the
   key Windows authenticates with; the ULLA key is held separately. The
   ACIB packet cipher `0x9a31c` builds
   AES-CCM B0 blocks with flags 0x49 (the BR/EDR Secure Connections
   format). So the CCM key comes from the link key through the standard
   LMP encryption setup (h3/h4/h5 or E1/E3). LMP runs in the clear until
   encryption starts, so a peer can observe what the buds negotiate.
   Remaining: confirm on the air which KDF is negotiated. A hidden device
   secret would require a non-standard LMP step; none has been seen.
3. **Finish the 0x25 fields and the UHI numbers.** Identify the 6-byte
   address (`0x1005e70a4`: Durant "5G Address" or the local BD_ADDR) and the
   allowedBands bit order (feature `fAllowedBands*` log at `0x1005e6b0c`).
   Map the UHI Connection Manager message ids (Create 5G Connection id at
   `0x1005e76dc`) and the inbound replies the buds send after 0x25
   (Pro 3 case `0x798e4` and others).
4. **Receive-only RF capture** of the buds after 0x25 (and 0x36) at 5 GHz
   UNII. See UHI-ARCHITECTURE §4.2.
   - Order of work:
     - (a) done 2026-12-11: the buds send nothing after the empty 0x25
       echo (2 runs, 30 s each). Source of the "scan event" traced: it is
       Durant's local "Set Allowed Bands Complete" (Connection Manager event
       2). The **host initiates** the 5 GHz link and the buds listen
       (UHI-ARCHITECTURE §4.2). Done: Create 5G Connection is
       vendor HCI 0xFF7B (UBO CreateConnection, mode 2), which is a
       standard BR/EDR page directly in the 5 GHz band (UHI-ARCHITECTURE
       §4.3). Channel model and modulation done (§4.4). The
       hop kernel is not in software, so the page-hop subset and order need
       either a capture of a real Vision Pro + Pro 3 session, or
       register-level tracing of the LC/PHY hop engine (low yield);
     - (b) **Dropped (2026-12-11):** the user has no Vision Pro, so there is
       no real session to observe. After Windows sends 0x25, the buds only
       page-scan, so a receive-only detector (ath9k or SDR) has nothing to
       see. Do not buy the ath9k card.
     - (c) **Replacement: active page probe** (needs a TX/RX SDR and a
       controlled RF environment).
       - Windows sends 0x25 (band 1). The SDR then transmits BR/EDR ID
         packets carrying the buds' access code across one 20 MHz window of
         UNII-1, cycling channels every 312.5 µs, while recording the same
         window.
       - A page-scan reply (an ID packet about 625 µs later on the same
         channel) proves the buds page-scan at 5 GHz. It also gives the scan
         channel and timing.
       - Analysis is offline, so no FPGA timing engine is needed for this
         step; full duplex on one AD936x is enough.
       - Sweep about 5 windows to cover UNII-1.
       - A negative result is inconclusive: it could be a wrong access code,
         wrong channel numbering or wrong modulation.
     - (d) Done 2026-12-11 (UHI-ARCHITECTURE §4.5):
       - the access code is the standard LAP/BCH sync word. ACIB has one
         generator (Pro 3 `0xe0f64`, Durant `0xe0b90`), checked by
         emulation; the key does not enter it. Durant pages the buds'
         classic BD_ADDR; the page-scan correlator uses the own-address
         global `0x10006a50` (slots 0–2) plus GIAC;
       - the UBO page-scan activity is interval 0x800 / window 0x12
         (1.28 s / 11.25 ms). rkof `0x5d926` sends vendor 0xFF7E in mode 2.
       - Toolkit: `development/ULLA/page_probe.py` (`verify`, `plan`, `tx`,
         `detect`), tests in `tests/test_page_probe.py`. The coherent
         detector finds 100 % of IDs at 0 dB SNR (1 MHz) with ±100 kHz CFO
         and h 0.28–0.35. UNII-1 plan: 6 windows of up to 16 channels,
         2.56 s each.
     - Hardware, when justified: LibreSDR (Zynq-7020, about $200), which
       also covers the later FPGA page/slot engine. AntSDR E310 if official
       openwifi support matters.
     - Regulatory: transmit only inside a shielded enclosure at minimum
       power, or under an experimental licence. An uncertified SDR
       radiating in UNII-1 in the open is not compliant.
   - Without a real Apple source there is no positive control. Every
     negative result in this item is inconclusive.
0. **End goal (user, 2026-12-11): a small USB dongle**, like a wireless
   mouse receiver.
   - To Windows it is a USB Audio Class 2 device (no driver; lossless PCM
     in).
   - Inside, a 5 GHz transceiver with IQ (MAX2829 class) plus a small FPGA
     or MCU runs the UBO/ULLA link: paging, hopping, 625 µs slots, AES-CCM.
   - The 0x25 trigger and key still go over Windows Bluetooth via NTPods.
   - Path: protocol on the LibreSDR bench first (items 4–5), then shrink
     the proven HDL and firmware into custom hardware.
   - No commodity chip fits: BT dongle chips are 2.4 GHz only; 5 GHz Wi-Fi
     SoCs have fixed PHYs.
5. **Radio choice after 1–4:** AD9361-class FPGA (openwifi-style HDL timing)
   as the bidirectional candidate; Nexmon BCM43455c0 only as a test
   transmitter.
6. **Windows host:** implement `IUllaRadio` with a Replay backend; the
   NTPods AAP driver carries 0x25/0x36. PCM path stays the validated staging.
7. **Reconnect test after 0x25 (user present, no new hardware).** Static
   lead: the buds' generic outgoing connection (rkof `0x5fb60`, called from
   `0x60158`) always sends vendor 0xFF7B. Its band mode and band come from
   the global that 0x25 sets (`0x20114208+6/7`). Only the 0x25 handler sets
   that global; the ULLA teardown `0xd755c` clears it. It is unknown whether
   the buds still page-scan at 2.4 GHz in mode 2 (0xFF7D mask, `0x5fa58`).
   - Test:
     1. Baseline: disconnect the Pro 3 from Windows, then reconnect from
        Windows, and time it.
     2. Send 0x25 (band 1), disconnect, then reconnect. Repeat 3 times.
   - Readings:
     - Reconnect fails or is delayed until case/teardown: 2.4 GHz page scan
       is suspended in mode 2. That is hardware evidence of the 5 GHz switch
       with no SDR.
     - Unchanged: the buds scan both bands, or teardown runs on disconnect.
       This is inconclusive for 5 GHz.
   - **Run 1 (2026-12-11 04:09Z), aborted at the baseline. No 0x25 sent.**
     - Windows does not reconnect a headset after a radio cycle on its own.
     - The radio restart wedged the NTPods AAP driver devnode
       (`CM_PROB_DRIVER_FAILED_PRIOR_UNLOAD`, then `CM_PROB_NEED_RESTART`,
       problem 14). This also happened at 02:58Z, before any 0x25. NTPods'
       fixer cannot clear it; **a reboot is required**.
     - Useful results:
       - A WinRT uncached SDP query (`Invoke-BtPage.ps1`) paged the buds at
         2.4 GHz in 5.1 s. That was about 35 min after two 0x25 runs, so
         2.4 GHz page scan was still active.
       - `Invoke-BtAudioReconnect.ps1` (KS `ONESHOT_RECONNECT` on the A2DP
         filter) restored the Windows audio link within 8 s.
   - **Run 2 (2026-12-11 15:28Z, after a reboot): done, no effect.**
     - A profile-level disconnect does not drop the ACL (Windows held it for
       over 54 s), so the link was dropped with the case lid and the buds
       reconnected by themselves (`link_monitor.py`).
     - Baseline: ACL back 12 s after the drop.
     - After an accepted 0x25 (UNII-1; empty echo at +204 ms): ACL back after
       16 s; AAP normal.
     - Readings, both [hw] and inconclusive for 5 GHz:
       - Case-lid closure probably runs the ULLA teardown (`0xd755c`).
       - Or the buds' reconnect page stays at 2.4 GHz.
       - Either way, 0x25 leaves no lasting state that blocks a normal
         reconnect. That makes 0x25 safe to use repeatedly.
     - HCI trace (15:44Z): on reconnect, **Windows pages the buds** (no
       incoming Connection_Request); the buds never page. Page time was
       1.8 s at baseline and 4.0 s after 0x25 (n=1; repeat before reading
       anything into it). The link uses AES-CCM (SC). After a 0x25 with
       address local/msb, the Windows link key still authenticates.
     - Done 15:52Z: 0x25 `--address local --address-order lsb` was
       accepted (echo at +78 ms). After a case cycle:
       - The first Windows page timed out (0x04, 5.1 s); the second
         connected in 0.48 s.
       - Authentication OK and AES-CCM, so no re-pair was needed.
       - Neither byte order displaced Windows' key: the 0x25 key is stored
         apart from the pairing key used at 2.4 GHz. Byte order is still
         unresolved.
       - Page times in these runs depend on when the lid is opened, so they
         are not evidence either way.
     - Not testable with this hardware: a link drop **without** the case
       (out of range). It would need RF shielding or distance, i.e. new
       physical setup.

# Development Roadmap

## Phase 0 - Workspace and Baseline

- [ ] Audit all upstream repositories and licenses
- [ ] Verify firmware ZIP files and hashes
- [ ] Extract firmware payloads
- [ ] Run existing OpenULLA tests
- [ ] Establish NTPods build environment
- [ ] Record current working functionality

## Phase 1 - NTPods Backend

- [ ] Audit Windows backend architecture
- [ ] Identify reusable drivers and services
- [ ] Separate backend from frontend
- [ ] Implement stable application-facing API
- [ ] Add device capability detection
- [ ] Establish automated tests

## Phase 2 - Windows Interface

- [ ] Design native Fluent sound flyout
- [ ] Implement tray integration
- [ ] Add battery and charging indicators
- [ ] Add listening mode controls
- [ ] Add conversation awareness
- [ ] Implement settings and persistence
- [ ] Add startup behavior

## Phase 3 - Device Identification and Popup

- [ ] Investigate AAP identity-key exchange
- [ ] Implement secure key storage
- [ ] Implement rotating address resolution
- [ ] Verify owned-device detection
- [ ] Implement case-opening popup
- [ ] Add device animations
- [ ] Test false positives with nearby AirPods

## Phase 4 - Spatial Audio

- [ ] Investigate Dolby Access compatibility
- [ ] Identify head-tracking data interface
- [ ] Implement sensor processing
- [ ] Evaluate Windows spatial audio integration
- [ ] Measure latency and verify rendering

## Phase 5 - Firmware Research

- [ ] Reproduce Max 2 vs Pro 3 binary comparison
- [ ] Compare ULLA controller functionality
- [ ] Compare DSP functions
- [ ] Decode relevant radio tuning parameters
- [ ] Identify product-specific restrictions
- [ ] Document Max 2 ULLA feasibility

## Phase 6 - Physical Layer

- [ ] Audit Colorfulshadow baseband implementation
- [ ] Obtain real HDR RF/IQ captures
- [ ] Implement automatic burst detection
- [ ] Implement synchronization and demodulation
- [ ] Determine symbol mapping
- [ ] Determine bit ordering
- [ ] Validate packet structure
- [ ] Investigate CRC and whitening
- [ ] Validate against independent captures

## Phase 7 - Hardware Transport

- [ ] Reproduce Pi 4B negotiation experiments
- [ ] Verify AirPods Pro 3 negotiation
- [ ] Verify AirPods Max 2 negotiation
- [ ] Establish controlled RF test environment
- [ ] Obtain first valid post-switch response
- [ ] Implement real-time communication
- [ ] Transmit verified audio frames
- [ ] Measure audio quality and latency

## Phase 8 - Windows Lossless Integration

- [ ] Connect verified ULLA transport to NTPods
- [ ] Implement Windows audio endpoint
- [ ] Implement automatic transport selection
- [ ] Implement conventional Bluetooth fallback
- [ ] Verify Apple Music, games and movies
- [ ] Verify microphone behavior
- [ ] Package stable releases

Phases 1-5 can progress independently of SDR availability.
Do not block ordinary Windows feature development on ULLA.

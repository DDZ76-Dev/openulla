# Project Goals

## A. Native Windows AirPods Experience

Build an NTPods-based Windows application with:

- Windows 11 Fluent Design and Mica styling
- Taskbar notification-area integration
- Compact macOS-inspired sound flyout
- Light and dark mode support
- Native DPI scaling
- Audio output device selection
- Per-device volume controls
- Individual earbud and case battery indicators
- Charging indicators
- Noise cancellation controls
- Transparency mode
- Adaptive audio controls
- Conversation awareness
- Personalized volume, where supported
- Ear detection
- Automatic play and pause
- Automatic reconnection
- Device-specific feature detection
- Support for multiple owned AirPods devices
- Minimal CPU and battery usage

Investigate genuine Windows Quick Settings integration,
but prefer a stable independent flyout over fragile
Windows Explorer modifications.

## B. Case Opening Popup

Implement an iOS/macOS-inspired notification when an
owned AirPods charging case opens.

Include:
- Device-specific animation or licensed rendering
- Left, right and case battery levels
- Charging status
- Connect button
- Automatic connection preference
- Automatic dismissal
- Configurable positioning
- Animation and notification preferences

## C. Reliable Device Identification

Prevent other people's AirPods from triggering popups.

Investigate:
- BLE Identity Resolving Keys (IRKs)
- Apple's AAP key exchange
- Rotating address resolution
- Advertisement encryption keys
- Windows paired-device identity
- Connected-device confirmation

Never rely solely on RSSI or model matching.

Store sensitive keys using Windows DPAPI or an
equivalent secure credential mechanism.

Ignore unrecognized devices unless the user explicitly
enables pairing discovery.

## D. Spatial Audio

Investigate compatibility with:
- Windows Spatial Sound
- Dolby Atmos for Headphones
- Apple Music
- Movies and gaming
- AirPods head-tracking sensors

Reuse Dolby Access where practical.

Do not duplicate spatial processing or apply two
binaural renderers simultaneously.

Investigate a legitimate system-wide head-tracking
implementation. Do not claim Dolby head tracking works
until experimentally demonstrated.

## E. ULLA Wireless Lossless Audio

Continue the Colorfulshadow OpenULLA research.

Targets:
- AirPods Pro 3
- AirPods Max 2
- AirPods Pro 2 USB-C
- Other confirmed compatible devices

Investigate:
- HDR4/HDR8 physical layer
- Symbol mapping and bit ordering
- Preamble and synchronization
- CRC and whitening
- Frequency hopping
- Media framing
- Audio sample packing
- Real-time RF scheduling
- Protocol-defined session security
- Bidirectional communication
- Audio latency

Ultimately support a dedicated Windows audio endpoint
with automatic fallback to standard Bluetooth.

Do not advertise lossless operation unless verified
end-to-end. Distinguish transport losslessness from
Windows audio mixing and resampling.

## F. AirPods Max 2 Research

Compare Max 2 and Pro 3 firmware.

Investigate:
- ACIB Bluetooth controller
- PHYB physical-layer firmware
- RKOF main application firmware
- SBD1 audio DSP
- TMAP radio tuning
- ULLA state machine
- Product-specific feature gates
- FCC radio capabilities

Previous analysis reported identical controller and PHY
binaries and ULLA-related identifiers in both products.
Independently reproduce these findings before relying
on them.

Determine whether Max 2 can negotiate ULLA without
headphone firmware modification.

## G. Hardware Strategy

Minimize hardware purchases.

Prefer:
1. Existing firmware and public research
2. Existing RF/IQ recordings
3. Borrowed university SDR equipment
4. Raspberry Pi 4B
5. HackRF
6. FPGA-based SDR only when justified

The Intel 8087:0036 Bluetooth controller was tested
through WSL USB passthrough. The positive control
succeeded, but all tested Apple ULLA commands returned
the unsupported-command baseline.

Do not repeat that experiment without a new hypothesis.

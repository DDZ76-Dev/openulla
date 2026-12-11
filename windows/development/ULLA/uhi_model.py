"""Reference model of Apple's UHI framing and message tables (visionOS 24M372).

Source evidence: research/UHI-ARCHITECTURE.md. Header layout from
-[UHICommand initCommand:withOID:andGID:] (libULLAConcierge 0x2b68b99fc);
ULLA Manager names from bluetoothd 0xbc1450; AACP relay layout from
bluetoothd 0x1002f64b4. This is a model for building a Windows host-side
implementation and backends; it does not talk to any hardware.
"""

from dataclasses import dataclass

MAX_COMMAND = 0x554
PART_PAYLOAD = 44
MULTIPART_THRESHOLD = 45   # payloads >= 45 bytes are split

ULLA_MANAGER = [
    "Session Start", "Session Start Confirm", "Session End", "Session End Confirm",
    "Stream Start", "Stream Start Confirm", "Stream End", "Stream End Confirm",
    "Get Metrics", "Metrics Event", "Start Stats", "Retrieve Error and RSSI Stats",
    "Error and RSSI Stats Data", "Lite Transition", "Lite Transition Thresholds",
    "Source KPIs", "Stop Metrics Counters", "Retrieve Stats", "Stats Data",
    "Source Underrun", "Source Overrun",
]

VALID_EVENT_TYPES = {0x103, 0x203, 0x303, 0x8000, 0x8002, 0x8100, 0x8102,
                     0x8201, 0x8202, 0x8400, 0x8502}

AACP_RELAYED_OPCODES = {0x02, 0x04, 0x06, 0x08, 0x09, 0x0E, 0x13, 0x16, 0x17,
                        0x19, 0x21, 0x23, 0x24, 0x31}


def header(oid: int, gid: int, multipart: bool = False) -> int:
    word = (oid & 0x3FF) | ((gid & 0xF) << 10) | 0x4000
    if multipart:
        word = (word & 0xFFF8FFFF) | 0x10000
    return word


def parse_header(word: int) -> dict:
    return {"oid": word & 0x3FF, "gid": (word >> 10) & 0xF,
            "fixed": bool(word & 0x4000), "multipart": (word >> 16) & 7}


def frame_command(oid: int, gid: int, payload: bytes) -> list[bytes]:
    """Split a command into the parts libULLAConcierge sends (header + <=44 B)."""
    if len(payload) > MAX_COMMAND:
        raise ValueError("command longer than UHI max")
    multi = len(payload) >= MULTIPART_THRESHOLD
    word = header(oid, gid, multi).to_bytes(4, "little")
    if not multi:
        return [word + payload]
    return [word + payload[i:i + PART_PAYLOAD] for i in range(0, len(payload), PART_PAYLOAD)]


def event_type(a: int, b: int) -> int:
    """Mirror of -[UHIEvent _getEventTypeWith:andGID:]."""
    if a >= 4 and b == 3:
        return 0xFFF03
    t = (a << 8) | b
    return t if t in VALID_EVENT_TYPES else 0xFFFFF


AAP_START_5G_SCAN = 0x25


@dataclass
class Start5GScan:
    """AAP 0x25 "start 5G scan" (bluetoothd aacp_client.c builder 0x1000cb28c,
    caller 0x1002d6fe4 "Send start 5G scan message to %s"; Pro 3 9B47 rkof
    handler 0x79730 reads the same fields).

    Body: address[6], allowed_bands u8, band_bit u8 (1 << band index), key[16].
    bluetoothd fills ``key`` with arc4random_buf(16) on first use and sends
    sixteen zero bytes once the key is persisted (flag at ULLAClient+0x281).
    ``address`` comes from ULLAClient 0x1005e70a4 (exact identity unconfirmed).
    """
    address: bytes
    allowed_bands: int
    band_bit: int
    key: bytes

    def body(self) -> bytes:
        if len(self.address) != 6 or len(self.key) != 16:
            raise ValueError("address is 6 bytes and key is 16 bytes")
        return (AAP_START_5G_SCAN.to_bytes(2, "little") + self.address
                + bytes([self.allowed_bands & 0xFF, self.band_bit & 0xFF]) + self.key)

    def frame(self) -> bytes:
        """Full AAP service-4 frame: 04 00 04 00 + body."""
        return bytes.fromhex("04000400") + self.body()

    @classmethod
    def parse(cls, body: bytes) -> "Start5GScan":
        if len(body) != 26 or int.from_bytes(body[:2], "little") != AAP_START_5G_SCAN:
            raise ValueError("not a 26-byte AAP 0x25 body")
        return cls(body[2:8], body[8], body[9], body[10:26])

    @property
    def key_is_stored_reference(self) -> bool:
        return self.key == bytes(16)


def create_5g_connection_payload(msg_id: int, key: bytes, peer: bytes) -> bytes:
    """Prefix of the UHI Connection Manager 'Create 5G connection' message as
    bluetoothd 0x1005e750c lays it out: u16 id, key[16], peer[6], then flag
    and band bytes (not modelled). The message id number is not yet mapped."""
    if len(key) != 16 or len(peer) != 6:
        raise ValueError("key is 16 bytes and peer is 6 bytes")
    return msg_id.to_bytes(2, "little") + key + peer


@dataclass
class AacpRelay:
    opcode: int
    peer: bytes
    args: bytes

    @classmethod
    def parse(cls, payload: bytes) -> "AacpRelay":
        if len(payload) < 8:
            raise ValueError("AACP relay needs opcode + 6-byte address")
        return cls(int.from_bytes(payload[:2], "little"), payload[2:8], payload[8:])

    @property
    def handled_by_bluetoothd(self) -> bool:
        return self.opcode in AACP_RELAYED_OPCODES

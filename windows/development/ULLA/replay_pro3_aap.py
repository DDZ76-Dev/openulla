"""Replay the Classic AAP start parser and response writer in Pro 3 9B47 RKOF."""

import argparse
import hashlib
import struct
from pathlib import Path

from replay_sink import RAM, run
from unicorn import UC_ARCH_ARM, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn import arm_const as reg

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"


def verify(image):
    if hashlib.sha256(image).hexdigest() != SHA:
        raise ValueError("expected AirPods Pro 3 9B47 RKOF")
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    cpu.mem_map(0, (len(image) + 0xFFF) & ~0xFFF)
    cpu.mem_write(0, image)
    cpu.mem_map(RAM, 0x90000)

    # The first stub is an event-log record constructor. The others are
    # logging calls. Stop before the real event queue or AAP transport.
    for hook in (0x32304, 0x1CCBC4, 0x1CC87C, 0x1CC8CE):
        cpu.mem_write(hook, b"\x70\x47")
    manager = struct.unpack_from("<I", image, 0x33ED0)[0]
    descriptor, packet, peer = (RAM + offset for offset in (0x100, 0x200, 0x300))
    cpu.reg_write(reg.UC_ARM_REG_R9, 0x36)
    run(cpu, 0x792B4, stop=0x79978)
    sample_peer = bytes.fromhex("665544332211")
    cpu.mem_write(peer, sample_peer)
    for mode in (0, 1):
        cpu.mem_write(packet, struct.pack("<HB", 0x36, mode))
        cpu.mem_write(descriptor, struct.pack("<I", packet))
        cpu.mem_write(descriptor + 0x12, struct.pack("<HHB", 3, 2, 1))
        parsed = run(cpu, 0x3CCEA, descriptor)
        if parsed != mode:
            raise ValueError("AAP start mode was not parsed correctly")
        for state in (1, 2, 7):
            cpu.mem_write(manager, bytes(0x100))
            cpu.mem_write(manager + 0xC, struct.pack("<I", state))
            cpu.reg_write(reg.UC_ARM_REG_R4, parsed)
            cpu.reg_write(reg.UC_ARM_REG_R5, peer)
            run(cpu, 0x33E7A, stop=0x33EA8 if state == 1 else 0x33EC0)
            if state == 1:
                if (
                    cpu.reg_read(reg.UC_ARM_REG_R0) != 3
                    or cpu.mem_read(manager + 4, 6) != sample_peer
                    or cpu.mem_read(manager + 0x29, 1) != bytes([mode])
                ):
                    raise ValueError("idle Classic/Lite request did not reach event 3")
            elif cpu.reg_read(reg.UC_ARM_REG_R4) != 0x198:
                raise ValueError("busy manager did not select its expected refusal")
    for status in (0, 0x1776):
        cpu.mem_write(descriptor, struct.pack("<IHHHBB", packet, 6, 6, 0, 2, 0))
        cpu.reg_write(reg.UC_ARM_REG_R5, descriptor)
        cpu.reg_write(reg.UC_ARM_REG_R8, status)
        run(cpu, 0x7AD7E, stop=0x7AD8E)
        if cpu.mem_read(packet, 6) != struct.pack("<HI", 0x37, status):
            raise ValueError("unexpected 0x37 status serialization")
    verify_flow_off(cpu, image, manager)
    print(
        "Pro 3: AAP 0x36 dispatch, mode byte, six session-state cases and two 0x37 replies matched"
    )


def verify_flow_off(cpu, image, manager):
    # Queue state 7 (DRAIN_HCI_QUEUE), event 5 (HCI_QUEUE_DRAINED).
    row_base, row_count = struct.unpack_from("<II", image, 0x22B3A8 + 7 * 8)
    rows = [
        struct.unpack_from("<III", image, row_base + 12 * i) for i in range(row_count)
    ]
    if (5, 0x0808, 0x34669) not in rows:
        raise ValueError("queue drain dispatch row differs")
    if run(cpu, 0x34668, stop=0x1CDF90) != 35:
        raise ValueError("queue drain callback did not request event 35")
    # Session state 4, event 35 (LOCAL_FLOW_OFF_DONE).
    row_base, row_count = struct.unpack_from("<II", image, 0x22B2BC + 4 * 8)
    rows = [
        struct.unpack_from("<IIII", image, row_base + 16 * i) for i in range(row_count)
    ]
    if (35, 5, 13, 0x335A9) not in rows:
        raise ValueError("session flow-off dispatch row differs")
    cpu.mem_write(manager + 0x14, struct.pack("<I", 2))
    cpu.reg_write(reg.UC_ARM_REG_R6, manager)
    sibling = struct.unpack_from("<I", image, 0x3372C)[0]
    for local, peer_state, peer_action, expected_stop in (
        (1, 0, 0, 0x7AD48),
        (0, 5, 1, 0x7AD48),
        (0, 4, 1, 0x3792C),
        (0, 5, 0, 0x3792C),
    ):
        cpu.mem_write(manager + 0x24, struct.pack("<I", local))
        cpu.mem_write(sibling + 4, bytes([peer_state]))
        cpu.mem_write(sibling + 0x18, struct.pack("<I", peer_action))
        status = run(cpu, 0x335F2, stop=expected_stop)
        if expected_stop == 0x7AD48 and status != 0:
            raise ValueError("flow-off host branch did not request 0x37/status 0")
    print(
        "Pro 3: queue-drain event 35 and four local/sibling flow-off branches matched"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rkof", type=Path)
    args = parser.parse_args()
    verify(args.rkof.read_bytes())


if __name__ == "__main__":
    main()

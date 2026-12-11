"""Find code references (ADRP+ADD/LDR) to strings in an arm64 Mach-O and disassemble around them.

Usage: macho_xref.py BINARY "string" [--window N]
Assumes __TEXT at file offset 0 / vmaddr 0x100000000 (true for the extracted
visionOS executables); prints each referencing site with a capstone listing
from the enclosing function start (nearest preceding PACIBSP/STP x29,x30 prologue).
"""
import argparse, struct, sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

BASE = 0x100000000


def sections(b):
    ncmds = struct.unpack_from('<I', b, 16)[0]; off = 32; out = {}
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', b, off)
        if cmd == 0x19:
            nsect = struct.unpack_from('<I', b, off + 64)[0]
            for i in range(nsect):
                s = off + 72 + i * 80
                sect = b[s:s + 16].rstrip(b'\0').decode(); seg = b[s + 16:s + 32].rstrip(b'\0').decode()
                addr, sz, foff = struct.unpack_from('<QQI', b, s + 32)
                out[f'{seg}.{sect}'] = (addr, sz, foff)
        off += size
    return out


def xrefs(b, text, target):
    addr, sz, foff = text
    words = memoryview(b)[foff:foff + sz].cast('I')
    hits = []
    for i in range(len(words)):
        w = words[i]
        if (w & 0x9F000000) != 0x90000000: continue
        rd = w & 31
        imm = ((w >> 29) & 3) | (((w >> 5) & 0x7FFFF) << 2)
        if imm & (1 << 20): imm -= 1 << 21
        pc = addr + i * 4
        page = (pc & ~0xFFF) + (imm << 12)
        if page != (target & ~0xFFF): continue
        for j in range(i + 1, min(i + 6, len(words))):
            v = words[j]
            if (v & 0xFF800000) == 0x91000000 and ((v >> 5) & 31) == rd:     # ADD imm
                if page + ((v >> 10) & 0xFFF) == target: hits.append(pc)
                break
    return hits


def func_start(b, text, pc):
    addr, sz, foff = text
    p = pc
    while p > addr:
        p -= 4
        w = struct.unpack_from('<I', b, foff + (p - addr))[0]
        if w == 0xD503237F:       # pacibsp
            return p
        if w == 0xD65F03C0 or w == 0xD65F0FFF:   # ret / retab: next insn starts a function
            return p + 4
    return addr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('binary'); ap.add_argument('string')
    ap.add_argument('--window', type=int, default=120)
    a = ap.parse_args()
    b = open(a.binary, 'rb').read()
    secs = sections(b); text = secs['__TEXT.__text']
    key = b'\0' + a.string.encode() + b'\0'
    i = b.find(key)
    if i < 0: sys.exit('string not found')
    target = BASE + i + 1
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for pc in xrefs(b, text, target):
        fs = func_start(b, text, pc)
        print(f'== ref at 0x{pc:x} in function starting 0x{fs:x}')
        n = max(a.window, (pc - fs) // 4 + 20)
        code = b[text[2] + (fs - text[0]): text[2] + (fs - text[0]) + n * 4]
        for ins in md.disasm(code, fs):
            print(f'  0x{ins.address:x}: {ins.mnemonic} {ins.op_str}')
            if ins.mnemonic in ('ret', 'retab') and ins.address > pc: break


if __name__ == '__main__':
    main()

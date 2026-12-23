"""Simulate the RTL8720D boot ROM and flashloader (1 MB flash) on a pty.

Corrupts one checksum and one write on purpose. SIGUSR1 dumps the flash to end.bin."""
import os
import pty
import random
import select
import signal
import struct
import sys
import tty

from ltchiptool.soc.ambd.util.ambdtool import checksum32

out = sys.argv[1]
SIZE = 0x100000
flash = bytearray(random.Random(1).randbytes(SIZE))
open(f"{out}/ref.bin", "wb").write(flash)
m, s = pty.openpty()
tty.setraw(m)
tty.setraw(s)
signal.signal(signal.SIGUSR1, lambda *_: open(f"{out}/end.bin", "wb").write(flash))


def rd(n):
    b = b""
    while len(b) < n:
        b += os.read(m, n - len(b))
    return b


def wr(b):
    while b:
        b = b[os.write(m, b) :]


def u(b):
    return int.from_bytes(b, "little")


ram, bad_sum, writes = bytes(4), True, 0
os.symlink(os.ttyname(s), f"{out}/tty")
while True:
    while ram == bytes(4) and not select.select([m], [], [], 0.1)[0]:
        wr(b"\x15")  # only the ROM talks while idle
    c = rd(1)[0]
    if c == 0x31:  # read dword
        rd(4)
        wr(b"\x31" + ram + b"\x15")
    elif c == 0x05:  # baud rate
        rd(1)
        wr(b"\x06")
    elif c == 0x07:  # XMODEM to RAM or flash
        wr(b"\x06\x15")
        first = True
        while (h := rd(1)[0]) != 4:
            n = {1: 128, 2: 1024}[h]
            p = rd(2 + 4 + n + 1)
            addr, data = u(p[2:6]), p[6 : 6 + n]
            if addr >= 0x08000000:
                o = addr - 0x08000000
                assert flash[o : o + n] == b"\xff" * n, "write without erase"
                writes += 1
                flash[o : o + n] = bytes(n) if writes == 70 else data
            elif first:
                ram = data[:4]
            first = False
            wr(b"\x06")
        wr(b"\x06")
    elif c == 0x17:  # erase
        p = rd(5)
        o, n = u(p[:3]), u(p[3:]) * 4096
        flash[o : o + n] = b"\xff" * n
        wr(b"\x06")
    elif c == 0x21:  # ID
        rd(2)
        wr(b"\x21\xef\x40\x14")
    elif c == 0x20:  # read flash
        p = rd(5)
        o, n = u(p[:3]), u(p[3:]) * 4096
        for i in range(n // 1024):
            d, q = flash[o + i * 1024 : o + (i + 1) * 1024], (i + 1) & 255
            wr(bytes([2, q, 255 - q]) + d + bytes([sum(d) & 255]))
            rd(1)
        wr(b"\x04")
        rd(1)
    elif c == 0x27:  # checksum
        p = rd(6)
        o, n = u(p[:3]), u(p[3:])
        v = checksum32(bytes(flash[o : o + n]))
        if o == 0x30000 and bad_sum:
            v, bad_sum = v ^ 1, False
        wr(b"\x27" + struct.pack("<I", v))

#!/usr/bin/env python3
"""Read the whole flash twice and compare the copies. Never writes to the flash."""
import argparse
import hashlib
import os
import sys
from pathlib import Path

from rtl8720d import CHUNK, FAST, connect, log, read_block, run

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("-p", "--port", default="/dev/ttyUSB0")
ap.add_argument("-o", "--out", type=Path, default=Path("backup"))
ap.add_argument("-b", "--baud", type=int, default=FAST, choices=(115200, 460800))
a = ap.parse_args()
a.out.mkdir(mode=0o700, parents=True, exist_ok=True)
copies = [a.out / "copy1.bin", a.out / "copy2.bin"]
if any(c.exists() for c in copies):
    sys.exit(f"{a.out} already contains copies; not overwriting")


def session():
    t, fid = connect(a.port)
    try:
        size = 1 << fid[2]
        if a.baud != 115200:
            t.change_baudrate(a.baud)
        for dst in copies:
            if dst.exists():
                continue
            part = dst.with_suffix(".bin.part")
            off = part.stat().st_size // CHUNK * CHUNK if part.exists() else 0
            log(dst.name, f"from {off:#x}")
            with open(part, "r+b" if off else "wb") as f:
                f.truncate(off)
                f.seek(off)
                while off < size:
                    f.write(read_block(t, off, CHUNK))
                    f.flush()
                    off += CHUNK
                    if off % (size // 8) == 0:
                        log(dst.name, f"{off * 100 // size}%")
            os.rename(part, dst)
        (a.out / "flash_id.txt").write_text(fid.hex() + "\n")
    finally:
        t.close()


run(a.port, session)
h = [hashlib.sha256(c.read_bytes()).hexdigest() for c in copies]
if h[0] != h[1]:
    sys.exit("THE COPIES DIFFER: do not flash anything, delete them and try again")
(a.out / "SHA256SUMS").write_text("".join(f"{x}  {c.name}\n" for x, c in zip(h, copies)))
log("COPIES MATCH", h[0])

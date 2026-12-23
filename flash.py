#!/usr/bin/env python3
"""Write OpenBeken (OpenRTL8720D_x.y.z.bin) at 0x0, verify each block and read it all back.

Requires a backup made with backup.py from the same flash chip."""
import argparse
import hashlib
import sys
from pathlib import Path

from rtl8720d import CHUNK, FAST, checksum32, connect, log, read_block, run

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("image", type=Path)
ap.add_argument("-p", "--port", default="/dev/ttyUSB0")
ap.add_argument("--backup", type=Path, default=Path("backup"))
a = ap.parse_args()

img = a.image.read_bytes()
if img[:8].hex() != "999996963fcc66fc" or len(img) % 0x1000:
    sys.exit("this does not look like a full RTL8720D .bin image")
try:
    want = bytes.fromhex((a.backup / "flash_id.txt").read_text())
    sums = [line.split() for line in (a.backup / "SHA256SUMS").read_text().splitlines()]
    ok = len(sums) == 2 and all(
        hashlib.sha256((a.backup / n).read_bytes()).hexdigest() == h for h, n in sums
    )
except (OSError, ValueError):
    ok = False
if not ok:
    sys.exit(f"no valid backup in {a.backup}; run backup.py first")
blocks = [(o, img[o : o + CHUNK]) for o in range(0, len(img), CHUNK)]


def session():
    t, fid = connect(a.port)
    try:
        if fid != want:
            sys.exit("this is not the flash chip from the backup; not writing")
        log("WRITING, do not touch anything")
        for off, blk in blocks:
            for n in range(4):
                try:
                    if t.flash_checksum(off, len(blk)) == checksum32(blk):
                        break
                    if n == 3:
                        raise RuntimeError("block verification failed")
                    t.flash_write(off, blk)
                except Exception as e:
                    log(f"write {off:#x}: {e!r}")
                    if n == 3:
                        raise
                    t.transfer_abort()
            log(f"{(off + len(blk)) * 100 // len(img)}%")
        log("reading everything back")
        t.change_baudrate(FAST)
        for off, blk in blocks:
            read_block(t, off, len(blk), expected=blk)
    finally:
        t.close()


run(a.port, session)
log("WRITTEN AND VERIFIED. Reset the gateway without the resistor.")

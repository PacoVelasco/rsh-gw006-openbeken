#!/usr/bin/env python3
"""Backup, flashing and cases that must be refused, against the simulator."""
import os
import random
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent


def cmd(script, *args):
    return subprocess.run([sys.executable, root / script, *args], timeout=60, capture_output=True, text=True)


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    sim = subprocess.Popen([sys.executable, root / "tests/simulator.py", d])
    try:
        while not (d / "tty").exists():
            assert sim.poll() is None, "simulator did not start"
            time.sleep(0.05)
        port, bk, img = ["-p", d / "tty"], d / "backup", d / "img"
        img.write_bytes(bytes.fromhex("999996963fcc66fc") + random.Random(2).randbytes(0x4B000 - 8))

        r = cmd("flash.py", img, *port, "--backup", bk)
        assert r.returncode and "no valid backup" in r.stderr, "must require a backup"

        r = cmd("backup.py", *port, "-o", bk)
        assert r.returncode == 0, r.stdout + r.stderr
        ref = (d / "ref.bin").read_bytes()
        assert (bk / "copy1.bin").read_bytes() == ref == (bk / "copy2.bin").read_bytes()
        assert cmd("backup.py", *port, "-o", bk).returncode, "must not overwrite"

        (bk / "flash_id.txt").write_text("684017")
        r = cmd("flash.py", img, *port, "--backup", bk)
        assert r.returncode and "not the flash chip" in r.stderr, "must refuse another chip"
        (bk / "flash_id.txt").write_text("ef4014")

        r = cmd("flash.py", img, *port, "--backup", bk)
        assert r.returncode == 0, r.stdout + r.stderr
        os.kill(sim.pid, signal.SIGUSR1)
        time.sleep(0.5)
        end, i = (d / "end.bin").read_bytes(), img.read_bytes()
        assert end == i + ref[len(i) :], "wrong final flash content"
        print("ALL OK")
    finally:
        sim.kill()

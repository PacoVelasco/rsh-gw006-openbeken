"""Shared helpers: detect download mode and open a session with the RTL8720D."""
import logging
import sys
import time
from importlib.resources import files

import serial
from ltchiptool.soc.ambd.util.ambdtool import AmbDTool, checksum32
from ltchiptool.util.logging import LoggingHandler

CHUNK = 0x10000
FAST = 460800
T0 = time.time()
LoggingHandler.get().level = logging.CRITICAL


def log(*args):
    print(f"{time.time() - T0:7.1f}s", *args, flush=True)


def wait_download(port, limit=3000):
    """The boot ROM sends 0x15 at 115200 baud while waiting for commands."""
    log("waiting for download mode...")
    end = time.time() + limit
    with serial.Serial(port, 115200, timeout=0.05) as s:
        w = b""
        while time.time() < end:
            w = (w + s.read(64))[-400:]
            if b"TY BOOT2" in w:
                log("normal boot detected, repeat the steps")
                w = b""
            if w.endswith(b"\x15" * 4):
                return log("DOWNLOAD MODE")
    sys.exit("timed out")


def connect(port):
    """Load the flashloader into RAM and return (tool, flash ID)."""
    t = AmbDTool(port, 115200)
    try:
        loader = files("ltchiptool.soc.ambd") / "stub/imgtool_flashloader_amebad.bin"
        t.loader_ensure(loader.read_bytes())
        time.sleep(0.2)
        fid = t.flash_read_id()
        if not 0x14 <= fid[2] <= 0x18:
            raise RuntimeError(f"unknown flash ID: {fid.hex()}")
        log(f"flash {fid.hex()} = {(1 << fid[2]) >> 20} MB")
        return t, fid
    except BaseException:
        t.close()
        raise


def read_block(t, off, size, expected=None):
    """Read a block and check it against the chip's checksum (and `expected`)."""
    for n in range(4):
        try:
            data = b"".join(t.flash_read(off, size, verify=False))
            if len(data) != size or t.flash_checksum(off, size) != checksum32(data):
                raise RuntimeError("wrong checksum or length")
            if expected is not None and data != expected:
                raise RuntimeError("content mismatch")
            return data
        except Exception as e:
            log(f"read {off:#x}: {e!r}")
            if n == 3:
                raise
            t.transfer_abort()


def run(port, session, attempts=6):
    """Run `session`; if it is interrupted, wait for download mode again."""
    for i in range(attempts):
        # A flashloader already in RAM stays silent, so the first attempt talks to it directly.
        if i:
            wait_download(port)
        try:
            return session()
        except Exception as e:
            log("no answer from the chip yet:" if i == 0 else "INTERRUPTED:", repr(e))
    sys.exit("too many failures")

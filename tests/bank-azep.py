"""Replay a user-supplied AZEP dump against stock. No file or device writes."""
from pathlib import Path
import hashlib
import runpy
import struct
import sys

import trace_banked as stock

if not __debug__ or len(sys.argv) != 3:
    raise SystemExit("python3 tests/bank-azep.py xmenu.dat AZEP.nds (assertions required)")
run = runpy.run_path(str(Path(__file__).with_name("bank-arm9.py")))["run"]
menu = Path(sys.argv[1])
arm = stock.arm9(menu, stock.XMENU)
with Path(sys.argv[2]).open("rb") as f:
    assert hashlib.file_digest(f, "sha1").hexdigest() == "02be55db55cf254bd064d2b3eb368b92a5b4156d"
    f.seek(0)
    header = f.read(0x4000)
    f.seek(struct.unpack_from("<I", header, 0x30)[0] & ~0x3fff)
    window = f.read(0x3c000)


def supply(h, w):
    h[:] = header
    w[:] = window


original = stock.new
for pages in (64, 128):
    stock.new = lambda a: original(a, pages)
    try:
        _, result, _, writes = stock.overlay(arm, supply)
    finally:
        stock.new = original
    assert result == 0 and len(b"".join(writes)) == stock.HALF
    for name, elf in [("xmenu.dat", "arm9/xulumenu-twl.elf"),
                      ("xulumenu.dsi", "arm9/xulumenu-twl.elf")]:
        run(Path(name).read_bytes(), elf, menu.read_bytes(), header + window, pages, b"".join(writes))
        print(name, pages, "pages, forced AZEP overlay matches corrected reference")

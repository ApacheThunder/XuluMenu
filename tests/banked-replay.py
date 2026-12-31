"""Run XuluMenu with an in-memory N-Card, then execute its ARM7 overlay in Unicorn."""

from expected_worker import corrected
import os, sys, tempfile, subprocess, struct, ctypes as ct
from pathlib import Path
from trace_banked import (
    Cart,
    BANKS,
    HALF,
    TYPES,
    LAST,
    SDB,
    dispatch,
    thumb_fixture,
    overlay,
    fixture,
    arm9,
    XMENU,
)

root = Path(__file__).resolve().parents[1]
source = root / "arm9/source"
stock = Path(sys.argv[1]).resolve()
arm = arm9(stock, XMENU)
sample = Path(sys.argv[2]).read_bytes() if len(sys.argv)>2 else None
assert __debug__
with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-D_POSIX_C_SOURCE=200809L",
            "-shared",
            "-fPIC",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(source),
            root / "tests/bank-fixture.c",
            *[
                source / "native" / (n + ".c")
                for n in [
                    "save-files",
                    "save-transport",
                    "save-session",
                    "save-record",
                    "bank-patch",
                ]
            ],
            "-o",
            "test.so",
        ],
        check=True,
    )
    lib = ct.CDLL("./test.so")
    lib.bank_patch.restype = ct.c_bool
    rootdir = Path("fat:")
    folder = rootdir / "dsystem"
    folder.mkdir(parents=True)
    (rootdir / "xmenu.dat").write_bytes(stock.read_bytes())
    if sample is not None:
        assert len(sample) == HALF and sample[12:16] == b"IREO"
        if sample[0x1e] == 0:
            import zlib
            # Preserve the exact observed failure stage for this retail revision.
            # The two fixed parts of autoload() are checked before dispatch().
            start = 0x4000 + (struct.unpack_from("<I",sample,0x30)[0] & 0x3fff)
            length = struct.unpack_from("<I",sample,0x3c)[0]
            binary = sample[start:start+length]
            assert len(binary) == length == 0x28f84 and zlib.crc32(binary) == 0x6960d3cb
            signature = stock.read_bytes()[0x4559c:0x4559c+40]
            assert signature[4:20] not in binary and signature[24:40] not in binary
            for pages in (64,128):
                pair = struct.pack("<III", *BANKS, pages)
                assert lib.bank_try_patch(ct.create_string_buffer(sample),pair) == 2  # BANK_PATCH_READY
            print("PASS IREO ARM7 layout matched independently of ROM map capacity")
    for mut in [dispatch(arm, i) for i in range(5)] + [thumb_fixture(arm)]:
        h, w = fixture(arm)
        mut(h, w)
        expected = b"".join(overlay(arm, mut)[3])
        buf = ct.create_string_buffer(bytes(h + w))
        assert lib.bank_patch(buf, struct.pack("<III", *BANKS, 64))
        assert corrected(expected) == buf.raw[:-1]
    lib.bank_overlay_map.restype = ct.c_bool
    rommap = (ct.c_uint32 * 18)(*range(18))
    override = (ct.c_uint32 * 16)(*range(100, 116))
    assert not lib.bank_overlay_map(rommap, 16, 0x8000, override, 16, 0xffff)
    assert not lib.bank_overlay_map(rommap, 18, 0x8000, override, 15, 0xffff)
    assert list(rommap) == list(range(18))
    assert lib.bank_overlay_map(rommap, 18, 0x8000, override, 16, 0xffff)
    assert list(rommap) == [100, 1] + list(range(101, 116)) + [17]
    rommap = (ct.c_uint32 * 18)(*range(18))
    assert not lib.bank_overlay_map(rommap, 18, 0x8000, override, 16, 0)
    assert lib.bank_overlay_map(rommap, 18, 0x8000, override, 16, 0x1b)
    assert list(rommap) == [100,1,101,3,103,104]+list(range(6,18))
    print("Six overlays, native IRQ vectors and sparse mapping passed.")
    file = rootdir / "test.SAV"
    rom = rootdir / "test.nds"
    record = folder / "lastsave.sdb"
    db = folder / "savetype.sdb"
    sdb = folder / "system.sdb"
    # Stock keeps both banks and a pending record on a real layout miss.
    # The unpatched game can change SRAM without triggering a bank switch.
    for stale in (False, True):
        c = Cart(arm, 128, bad=True)
        if sample is not None:
            assert len(sample) == HALF and sample[12:16] == b"IREO"
            offset = struct.unpack_from("<I", sample, 0x30)[0] & ~0x3fff
            assert 0x4000 <= offset <= 0x1000000
            # A changed dispatcher is still a miss, even for a familiar ID.
            altered=bytearray(sample)
            altered[0x4000+(struct.unpack_from("<I",sample,0x30)[0]&0x3fff)+0x644+0xf4dc]^=1
            c.fs["/test.nds"] = sample[:0x4000] + bytes(offset-0x4000) + bytes(altered[0x4000:])
            c.fs[TYPES] = b"IREO" + struct.pack("<I", 4)
        if stale:
            c.fs[SDB] = b"old overlay"
        c.launch()
        import trace_banked
        assert c.cmd == trace_banked.MAP_SELECT + trace_banked.PAIR
        assert ("open", SDB, 0) not in c.events
        db.write_bytes(c.fs[TYPES])
        rom.write_bytes(c.fs["/test.nds"])
        file.write_bytes(c.saved)
        if stale:
            sdb.write_bytes(c.fs[SDB])
        lib.initialize(128)
        prior_prompts = lib.prompt_count()
        menu = rootdir / "xmenu.dat"
        menu.rename(rootdir / "hidden")
        assert lib.stage_route() == -1 and not record.exists() and lib.changes() == 0
        (rootdir / "hidden").rename(menu)
        db.write_bytes(c.fs[TYPES][:-8])
        assert lib.stage_route() == -1 and not record.exists() and lib.changes() == 0
        db.write_bytes(c.fs[TYPES])
        assert lib.prompt_count() == prior_prompts, "hard errors must not offer a bypass"
        lib.choose_unpatched(0)
        original_files = {p:p.read_bytes() for p in rootdir.rglob("*") if p.is_file()}
        assert lib.stage_route() == -2 and lib.changes() == 0
        assert original_files == {p:p.read_bytes() for p in rootdir.rglob("*") if p.is_file()}
        assert lib.prompt_count() == prior_prompts + 1
        lib.choose_unpatched(1)
        assert lib.stage_route() == 0 and record.read_bytes() == c.fs[LAST]
        assert lib.prompt_count() == prior_prompts + 2
        lib.choose_unpatched(0)
        print("PASS unsupported layout cancel without writes, explicit launch and hard errors")
        assert sdb.exists() == stale
        if stale:
            assert sdb.read_bytes() == b"old overlay"
        c.sram[:] = b"Z" * HALF
        c.writeback()
        assert lib.stage(bytes(c.sram)) and not record.exists()
        assert file.read_bytes() == c.fs["/test.SAV"] == c.saved
        if stale:
            sdb.unlink()
    print("PASS patch miss with absent/stale overlay, no fallback on missing resources or keys")
    for pages in (64, 128):
        for active in (0, 1):
            c = Cart(arm, pages)
            c.launch()
            lib.initialize(pages)
            db.write_bytes(c.fs[TYPES])
            rom.write_bytes(c.fs["/test.nds"])
            file.write_bytes(c.saved)
            sdb.write_bytes(c.fs[SDB])
            # A verified blank pair can be initialized on first use.
            # An unreadable bank must stop before overlay publication.
            for existing in (False, True):
                if existing:
                    file.write_bytes(c.saved)
                else:
                    file.unlink()
                for corrupt in (False, True):
                    lib.initialize(pages)
                    if corrupt:
                        lib.corrupt()
                    else:
                        lib.set_half(0, None)
                        lib.set_half(1, None)
                    if corrupt:
                        assert lib.stage_route() == -1 and lib.changes() == 0
                    else:
                        assert lib.stage_route() == 1 and lib.changes() == 256
                        blank = ct.create_string_buffer(HALF * 2)
                        lib.fetch(blank)
                        assert blank.raw == (c.saved if existing else bytes([255]) * (2*HALF))
                        record.unlink()
                        sdb.write_bytes(c.fs[SDB])
                    assert not record.exists() and sdb.read_bytes() == c.fs[SDB]
                    assert file.exists() == existing
                    if existing:
                        assert file.read_bytes() == c.saved
            lib.initialize(pages)
            original = rom.read_bytes()
            rom.write_bytes(bytes(len(original)))
            assert not lib.stage(None) and lib.changes() == 0 and not record.exists()
            rom.write_bytes(original)
            damaged = bytearray(sdb.read_bytes())
            damaged[0x250] ^= 1
            sdb.write_bytes(damaged)
            assert not lib.stage(None) and lib.changes() == 0 and not record.exists()
            stock_overlay = c.fs[SDB]
            sdb.write_bytes(stock_overlay)
            lib.weak_copy()  # Bank 2, one failed ECC replica, stable main data
            assert lib.stage_route() == 1
            assert record.read_bytes() == c.fs[LAST] and sdb.read_bytes() == corrected(c.fs[SDB])
            assert rom.read_bytes() == original and db.read_bytes() == c.fs[TYPES]
            staged = ct.create_string_buffer(HALF * 2)
            lib.fetch(staged)
            assert staged.raw == c.saved
            c.fs[SDB] = sdb.read_bytes()
            for i, b in enumerate(BANKS):
                for j in range(0, HALF, c.block):
                    at = i * HALF + j
                    c.nand[b + j] = staged.raw[at : at + c.block]
            import trace_banked as trace
            from sim22 import sram_fifo
            old_hook = trace.intercept
            # Model the 2 KiB bulk flush, execute the real partial read path.
            def hooks(u, sites, cb):
                def filter_read(addr, x, y, n, arg):
                    if addr == trace.RUNTIME + 0x9c4 and n != 2048:
                        return None
                    return cb(addr, x, y, n, arg)
                old_hook(u, sites, filter_read)
            trace.intercept = hooks
            try:
                c.attach_runtime()
            finally:
                trace.intercept = old_hook

            expected = bytearray(c.saved)
            for off, blob in [(HALF - 4, b"12345678"), (active * HALF + 64, b"new data")]:
                c.io(off, len(blob), blob)
                expected[off : off + len(blob)] = blob
            sram_fifo.attach(c.u,c.sram)
            assert c.io(HALF - 4, 8) == b"12345678"
            assert c.io(active * HALF + 64, 8) == b"new data"
            assert c.io(active * HALF + 252, 8) == expected[active * HALF + 252:active * HALF + 260]
            assert (rootdir / "xmenu.dat").read_bytes() == stock.read_bytes()
            # Both banks erased, or a duplicate address, must leave the pending owner intact.
            before = lib.changes()
            lib.set_half(0, None)
            lib.set_half(1, None)
            assert not lib.stage(bytes(c.sram))
            db.write_bytes(c.fs[TYPES][:-4] + struct.pack("<I", BANKS[0]))
            assert not lib.stage(bytes(c.sram))
            db.write_bytes(c.fs[TYPES])
            bank = BANKS[1 - active]
            lib.set_half(1 - active, b"".join(c.nand[bank + j] for j in range(0, HALF, c.block)))
            assert not lib.stage(bytes([255]) * HALF)
            lib.corrupt()
            if active == 0:
                assert not lib.stage(bytes(c.sram))
            lib.corrupt()
            assert record.read_bytes() == c.fs[LAST] and file.read_bytes() == c.saved
            # A live record may still refer to the pre-fix overlay on upgrade.
            damaged = bytearray(c.fs[SDB])
            damaged[0xbf0] ^= 1
            sdb.write_bytes(damaged)
            assert not lib.stage(bytes(c.sram)) and record.read_bytes()==c.fs[LAST]
            sdb.write_bytes(stock_overlay if active==0 else c.fs[SDB])
            if active == 0:
                lib.weak_copy()  # pending high bank still has two matching replicas
            assert lib.stage(bytes(c.sram))
            assert not record.exists() and file.read_bytes() == expected
            assert (rootdir / "test.SAV.xulu-4m-bak").read_bytes() == c.saved
            assert lib.changes() == before
            print(f"PASS {pages} pages, SRAM bank {active}, 524288 bytes, backup and error paths")

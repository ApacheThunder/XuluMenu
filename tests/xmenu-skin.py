"""Replay stock XMenu theme functions, mocking file I/O and comparing the DS renderer."""

import struct, hashlib, subprocess, sys, tempfile, zipfile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_SP,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
)
from pathlib import Path

B = 0x02000000
root = Path(__file__).resolve().parents[1]
starter = zipfile.ZipFile(sys.argv[1])
stock = starter.read("xmenu.dat")
assert (
    hashlib.sha256(stock).hexdigest()
    == "e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1"
)
rom = stock[512 : 512 + 0xCC800]


def machine():
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(B, 0x400000)
    u.mem_map(0x04000000, 0x5000)
    u.mem_write(B, rom)
    u.reg_write(UC_ARM_REG_SP, 0x023FF000)
    u.reg_write(UC_ARM_REG_LR, 0x023FFFF0)
    return u


def hook(u, addr, fn):
    def h(u, pc, size, data):
        a, b, c, d = [
            u.reg_read(r)
            for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        ]
        v = fn(a, b, c, d)
        if v != None:
            u.reg_write(UC_ARM_REG_R0, v)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    u.hook_add(UC_HOOK_CODE, h, begin=B + addr, end=B + addr)


def run(u, start):
    try:
        u.emu_start(B + start, 0x023FFFF0, count=12000000)
    except:
        print(hex(u.reg_read(UC_ARM_REG_PC)))
        raise
    assert u.reg_read(UC_ARM_REG_PC) == 0x023FFFF0, hex(u.reg_read(UC_ARM_REG_PC))


# Use the real section/key matcher and integer conversion. Substitute file
# input and the sprintf that surrounds the requested section with brackets.
def ini(text):
    u = machine()
    lines = text.splitlines()

    def rewind(*args):
        nonlocal pos
        pos = 0

    pos = 0

    def getline(a, b, c, d):
        nonlocal pos
        if pos == len(lines):
            return 0
        u.mem_write(b, lines[pos] + b"\0")
        pos += 1
        return 1

    def fmt(a, b, c, d):
        u.mem_write(a, b"[" + bytes(u.mem_read(c, 20)).split(b"\0")[0] + b"]\0")

    hook(u, 0x27968, lambda *args: 0x02310000)
    hook(u, 0x272BC, lambda *args: 0)
    hook(u, 0x2A74C, rewind)
    hook(u, 0x57D8, getline)
    hook(u, 0x2AD98, fmt)
    run(u, 0x680C)
    return u


names = [
    "MSGCOLOR",
    "HEADCOLOR1",
    "HEADCOLOR2",
    "BOXCOLOR",
    "BOTTCOLOR1",
    "BOTTCOLOR2",
    "SCROCOLOR1",
    "SCROCOLOR2",
    "SCROCOLOR3",
]
sample = "".join(
    "[%s]\nR=%d\nG=%d\nB=%d\n" % (name, 3 * i + 1, 3 * i + 2, 3 * i + 3)
    for i, name in enumerate(names)
).encode()


# Only allocation and file services are stubbed in the ARM9 BMP reader.
def bmp(data):
    u = machine()
    hook(u, 0x27968, lambda *args: 0x02310000)
    hook(u, 0x2758C, lambda *args: 0)
    hook(
        u,
        0x2BB90,
        lambda a, b, c, d: u.mem_write(b + 24, struct.pack("<I", len(data))) or 0,
    )
    hook(u, 0x1F1E8, lambda *args: 0x02120000)

    def copy(a, b, c, d):
        assert b * c == len(data)
        u.mem_write(a, data)
        return c

    hook(u, 0x27C84, copy)
    hook(u, 0x272BC, lambda *args: 0)
    hook(u, 0x1E880, lambda *args: 0)
    for r, v in zip(
        (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3),
        (0x020439E8, 0x02200000, 256, 192),
    ):
        u.reg_write(r, v)
    run(u, 0x304C)
    assert u.reg_read(UC_ARM_REG_R0) == 1
    return bytes(u.mem_read(0x02200000, 256 * 192 * 2))


def colors(text):
    u = ini(text)
    triples = [
        (0x65740, 0x65744, 0x65748),
        (0x1D0D7C, 0x1D0D80, 0x6570C),
        (0x65710, 0x65714, 0x1D0D84),
        (0x65718, 0x6571C, 0x65720),
        (0x1D0D88, 0x1D0D8C, 0x65724),
        (0x65728, 0x6572C, 0x1D0D90),
        (0x1D0D94, 0x65730, 0x1D0D98),
        (0x65734, 0x1D0D9C, 0x65738),
        (0x6573C, 0x1D0DA0, 0x1D0DA4),
    ]
    out = []
    for triple in triples:
        out.append(
            0x8000
            | sum(
                u.mem_read(B + offset, 1)[0] << (i * 5)
                for i, offset in enumerate(triple)
            )
        )
    return out + list(struct.unpack("<9H", u.mem_read(B + 0x65780, 18)))


def panel(data, add, sub):
    u = machine()
    u.mem_write(0x020CCAD0, struct.pack("<I", 0x02200000))
    u.mem_write(0x02200000, data)
    u.mem_write(0x023FF000, struct.pack("<II", add, sub))
    for reg, n in zip(
        (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), (0, 0, 255, 15)
    ):
        u.reg_write(reg, n)
    run(u, 0x3754)
    return bytes(u.mem_read(0x02200000, 256 * 16 * 2))


def check(folder, exe, name, config, upper, lower):
    for fn, data in [
        ("GLOBAL.INI", config),
        ("C_FILE.BMP", upper),
        ("DESKTOP.BMP", lower),
    ]:
        (folder / fn).write_bytes(data)
    actual = subprocess.check_output([exe, folder])
    table = colors(config)
    assert list(struct.unpack_from("<18H", actual)) == table, (
        struct.unpack_from("<18H", actual),
        table,
    )
    a, b = bmp(upper), bmp(lower)
    n = len(a)
    assert actual[36 : 36 + n] == a, name + " top"
    assert actual[36 + n : 36 + 2 * n] == b, name + " bottom"
    offset = 36 + 2 * n
    for i in (1, 4, 6):
        expected = panel(b, table[i], table[i + 1])
        assert actual[offset : offset + len(expected)] == expected, name + " shade"
        offset += len(expected)
    print("PASS", name, "all 18 colors, 98304 background pixels and three panel blends")


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    exe = folder / "skin-check"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-O2",
            "-Wall",
            "-Werror",
            root / "tests/xmenu-skin.cpp",
            "-o",
            exe,
        ],
        check=True,
    )
    iniFile, upper, lower = [
        starter.read("DSYSTEM/" + n)
        for n in ("GLOBAL.INI", "C_FILE.BMP", "DESKTOP.BMP")
    ]
    check(folder, exe, "starter 8-bit", iniFile, upper, lower)
    guide = (root / "docs/xmenu-colors.md").read_text()
    example = guide.split("```ini\n", 1)[1].split("```", 1)[0].replace("\n", "\r\n")
    check(folder, exe, "documented GLOBAL.INI", example.encode(), upper, lower)
    fat = struct.unpack_from("<I", stock, 0x48)[0]
    raw = [stock[a:b] for a, b in struct.iter_unpack("<II", stock[fat : fat + 24])]
    check(folder, exe, "internal 24-bit", raw[2], raw[0], raw[1])
    custom = (
        sample
        + b"[WAITICO]\n"
        + b"".join(
            ("%s%d=%d\n" % (key, i, i + row * 9)).encode()
            for row, key in enumerate("RGB")
            for i in range(1, 10)
        )
    )
    check(folder, exe, "distinct custom RGB", custom, lower, raw[0])

    # Preserve unrelated files and reject broken components independently.
    initial = {p: p.read_bytes() for p in folder.glob("*") if p != exe}

    def expect(mask):
        subprocess.run([exe, folder, str(mask)], check=True)

    expect(7)
    alternate = folder / "DESKTOP2.BMP"
    for image in (upper,raw[1]):
        alternate.write_bytes(image)
        assert subprocess.check_output([exe,folder,"15"]) == bmp(image)
    alternate.write_bytes(raw[1][:-1])
    expect(7)
    alternate.unlink()
    expect(7)
    print("PASS indexed and truecolor DESKTOP2, missing/truncated image fallback")
    assert all(p.read_bytes() == content for p, content in initial.items())
    (folder / "DESKTOP.BMP").write_bytes(raw[1][:-1])
    expect(3)
    (folder / "GLOBAL.INI").write_bytes(b"[DLDI]\nENABLE=1\n")
    expect(2)
    (folder / "C_FILE.BMP").unlink()
    expect(0)
    (folder / "GLOBAL.INI").write_bytes(
        b"\xef\xbb\xbf[ msgcolor ]\n;" + b"x" * 300 + b"\n R = 5 ; ok\n"
    )
    expect(1)
    (folder / "GLOBAL.INI").unlink()
    (folder / "DESKTOP.BMP").write_bytes(lower)
    expect(4)
    print("PASS partial, malformed, BOM, nonvisual INI and read-only loading")

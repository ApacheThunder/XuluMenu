"""Replay an exported library against a linked ARM9 menu, mocking only file I/O."""
import argparse
import csv
import struct
import subprocess
import sys
import zlib
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from library_review import review
from savetype_audit import parse_db

STOP = 0x023F0000
PATH = STOP + 256
CODE = PATH + 64


def verify(image, elf, database, library):
    games = parse_db(database)
    symbols = {f[2]: int(f[0], 16) for line in subprocess.check_output(
        ['arm-none-eabi-nm', elf], text=True).splitlines() if len(f := line.split()) == 3}
    offset, _, base, length = struct.unpack_from('<4I', image, 32)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x02000000, 0x400000)
    cpu.mem_write(base, image[offset:offset+length])
    cpu.mem_write(PATH, b'fat:/test.nds\0')
    cursor = 0

    def io(u, pc, size, name):
        nonlocal cursor
        a,b,c,d = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
        result = 0
        if name == 'stat':
            assert bytes(u.mem_read(a,14)) == b'fat:/test.4MB\0'
            if marker:
                u.mem_write(b,bytes(96))
                u.mem_write(b+8,struct.pack('<I',0x8000))
            else:
                result = 0xffffffff
        elif name == 'fopen':
            assert bytes(u.mem_read(a,48)).split(b'\0')[0] == b'fat:/dsystem/savetype.sdb'
            assert bytes(u.mem_read(b,3)) == b'rb\0'
            cursor = 0
            result = 1
        elif name == 'fread':
            assert (b,c,d) == (1,8,1)
            if cursor < len(database):
                u.mem_write(a,database[cursor:cursor+8])
                cursor += 8
                result = 8
        else:
            assert name == 'fclose' and a == 1
        u.reg_write(UC_ARM_REG_R0,result)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))

    for name in ('stat','fopen','fread','fclose'):
        cpu.hook_add(UC_HOOK_CODE,io,name,begin=symbols[name],end=symbols[name])
    with library.open() as f:
        expected = review(f)
    with library.open() as f:
        records = list(csv.DictReader(f))
    actual = []
    for row in records:
        code = row['code']
        assert row['cart_first'] == str(games.get(code,['-'])[0]), (code,'database snapshot mismatch')
        marker = row['marker_4mb'] == '1'
        cpu.mem_write(CODE,code.encode())
        cpu.reg_write(UC_ARM_REG_SP,STOP-256)
        cpu.reg_write(UC_ARM_REG_LR,STOP|1)
        cpu.reg_write(UC_ARM_REG_R0,PATH)
        cpu.reg_write(UC_ARM_REG_R1,CODE)
        cpu.emu_start(symbols['xulu_launch_selector']|1, STOP, count=2_000_000)
        assert cpu.reg_read(UC_ARM_REG_PC) == STOP
        actual.append((code,row['revision'],row['header_crc'],cpu.reg_read(UC_ARM_REG_R0)))
    assert actual and sorted(actual) == [r[:4] for r in expected], actual
    print(f'PASS {zlib.crc32(image):08X} linked DS selector for {len(actual)} library entries')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('menu','elf','database','library'):
        parser.add_argument(arg,type=Path)
    args = parser.parse_args()
    verify(args.menu.read_bytes(),args.elf,args.database.read_bytes(),args.library)

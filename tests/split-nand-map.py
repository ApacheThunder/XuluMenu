"""Exercise the compiled ROM resolver on a 2 GiB N-Card with a pending block."""
from pathlib import Path
from struct import pack, unpack_from
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

MAP, RESULT, STOP = 0x02200000, 0x02210000, 0x02211000
TABLE, LOGICAL = 0x02220000, 0x02221000


def check(path, pages, boundary, case):
    elf = path.read_bytes()
    rows = subprocess.check_output(['arm-none-eabi-nm', path], text=True).splitlines()
    symbols = {f[2]: int(f[0], 16) for row in rows if len(f := row.split()) == 3}
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x02000000, 0x1000000)
    cpu.mem_map(0x01000000, 0x10000)
    pos = unpack_from('<I', elf, 28)[0]
    stride, count = unpack_from('<HH', elf, 42)
    for i in range(count):
        _, offset, dest, _, size = unpack_from('<5I', elf, pos + i * stride)
        if size:
            cpu.mem_write(dest, elf[offset:offset + size])

    def set_state(name, fmt, value):
        cpu.mem_write(symbols['nrio_' + name], pack('<' + fmt, value))

    block_size = pages * 2048
    base = 64 * block_size
    zone = 0x80000000 // block_size // 64 - 2
    bias = 62 * pages
    # The second 16 KiB chunk of logical block 9 crosses a page boundary.
    lba = ((zone * 62 + 9) * pages + 8) * 4 - bias
    for name, value in [('sector_base', bias), ('sector_capacity', (zone + 1)*62*pages*4 - bias),
                        ('nand_data_base', base), ('nand_end', 0x80000000),
                        ('physical_block_table', TABLE), ('logical_block_map', LOGICAL)]:
        set_state(name, 'I', value)
    set_state('current_zone', 'H', zone)
    for name, value in [('pages_per_block', pages), ('page_in_block_mask', pages - 1),
                        ('sectors_per_block_shift', pages.bit_length() - 1),
                        ('pending_logical_block', 9), ('pending_page_count', 8 + boundary),
                        ('pending_physical_block', 8), ('old_physical_block', 6)]:
        set_state(name, 'B', value)
    cpu.mem_write(LOGICAL + 9, bytes([6]))
    cpu.mem_write(TABLE, pack('<64I', *range(zone * 64, zone * 64 + 64)))
    old = base + (zone * 64 + 6) * block_size + 0x4000
    new = old + 2 * block_size
    reads = []

    def read_page(machine, pc, size, context):
        address = machine.reg_read(UC_ARM_REG_R1)
        reads.append(address)
        start = new if address >= new else old
        page = (address - start) // 2048
        assert 0 <= page < 8
        data = bytearray([page + 1]) * 2048
        spare = bytearray(64)
        spare[0:2] = bytes([0x55, 0xaa])
        spare[11] = 9
        if start == new:
            if case in ('suffix', 'different') and page == boundary - 1:
                data[-1] ^= 1
            if case in ('prefix', 'different') and page == 7:
                data[-1] ^= 1
            if case == 'ecc':
                spare[8] ^= 1
        if case == 'floating':
            data[:] = b'\xff' * 2048
            spare[:] = b'\xff' * 64
        machine.mem_write(machine.reg_read(UC_ARM_REG_R2), bytes(data))
        machine.mem_write(machine.reg_read(UC_ARM_REG_R3), bytes(spare))
        machine.reg_write(UC_ARM_REG_R0, int(case != 'fault'))
        machine.reg_write(UC_ARM_REG_PC, machine.reg_read(UC_ARM_REG_LR))

    read = symbols['read_slot_page']
    cpu.hook_add(UC_HOOK_CODE, read_page, begin=read, end=read)
    cpu.mem_write(MAP, pack('<I', lba))
    cpu.mem_write(RESULT, pack('<I', 1))
    cpu.reg_write(UC_ARM_REG_SP, symbols['__sp_usr'])
    cpu.reg_write(UC_ARM_REG_LR, STOP | 1)
    cpu.reg_write(UC_ARM_REG_R0, symbols['physical_sector'] | 1)
    cpu.reg_write(UC_ARM_REG_R1, symbols.get('equal_pending_pages', 0) | 1 if 'equal_pending_pages' in symbols else 0)
    if 'equal_pending_pages' in symbols:
        cpu.reg_write(UC_ARM_REG_R2, 0)
        cpu.reg_write(UC_ARM_REG_R3, MAP)
        cpu.mem_write(symbols['__sp_usr'], pack('<I', RESULT))
    else:
        cpu.reg_write(UC_ARM_REG_R2, MAP)
        cpu.reg_write(UC_ARM_REG_R3, RESULT)
    cpu.emu_start(symbols['xulu_resolve_rom_map'] | 1, STOP, count=1000000)
    assert cpu.reg_read(UC_ARM_REG_PC) == STOP
    success = cpu.reg_read(UC_ARM_REG_R0) == 0
    assert bool(reads) == (0 < boundary < 8 and 'equal_pending_pages' in symbols)
    if boundary in (0, 8) or (case in ('prefix', 'suffix') and 'equal_pending_pages' in symbols):
        expected = new if boundary == 8 or (boundary and case == 'suffix') else old
        assert success and cpu.mem_read(MAP, 4) == pack('<I', expected)
    else:
        assert not success and cpu.mem_read(RESULT, 4) == bytes(4)
        assert cpu.mem_read(RESULT + 24, 4) == pack('<I', lba + boundary * 4)


for filename in sys.argv[1:]:
    for pages in (64, 128):
        for boundary in range(9):
            for case in ('prefix', 'suffix', 'different', 'floating', 'ecc', 'fault'):
                check(Path(filename), pages, boundary, case)
    print(filename, 'passed 108 pending-block cases')

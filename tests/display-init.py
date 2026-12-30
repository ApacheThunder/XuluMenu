"""Check the linked ARM9 display reset before IRQ setup. Requires Unicorn."""
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP


def verify(elf, rom):
    rows = subprocess.check_output(['arm-none-eabi-nm', elf], text=True).splitlines()
    symbols = {w[2]: int(w[0], 16) for line in rows if len(w := line.split()) == 3}
    image = Path(rom).read_bytes()
    offset, _, base, length = unpack_from('<4I', image, 32)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x02000000, 0x1000000)
    cpu.mem_map(0x04000000, 0x10000)
    cpu.mem_write(base, image[offset:offset+length])
    cpu.reg_write(UC_ARM_REG_SP, 0x023f0000)
    writes = []
    controls = range(0x040000b8, 0x040000dd, 12)

    def record(u, access, addr, size, value, data):
        writes.append((addr, addr+size))
        if addr in controls and value & 0x80000000:
            dst = int.from_bytes(u.mem_read(addr-4, 4), 'little')
            count = (value & 0x1fffff) or 0x200000
            writes.append((dst, dst+count*(4 if value & 0x04000000 else 2)))

    def complete(u, access, addr, size, value, data):
        if addr in controls:
            u.mem_write(addr, bytes(4))

    cpu.hook_add(UC_HOOK_MEM_WRITE, record)
    cpu.hook_add(UC_HOOK_MEM_READ, complete)
    cpu.emu_start(symbols['initSystem'] | 1, symbols['irqInit'], count=10000)
    assert cpu.reg_read(UC_ARM_REG_PC) == symbols['irqInit']
    for start, end in writes:
        assert end <= 0x04000006 or start >= 0x04000008, f'{rom}: VCOUNT write {start:#x}..{end:#x}'
    for reg in (0x04000000, 0x04001000, 0x04000008, 0x04001008, 0x05000000, 0x07000000, 0x06800000):
        assert any(a <= reg < b for a,b in writes), f'{rom}: missed reset at {reg:#x}'
    print('PASS', rom, 'VCOUNT untouched, both engines, palettes, OAM and VRAM reset')


if __name__ == '__main__':
    if len(sys.argv) == 3:
        verify(*sys.argv[1:])
    else:
        verify('arm9/xulumenu-twl.elf', 'xmenu.dat')
        verify('arm9/xulumenu-twl.elf', 'xulumenu.dsi')
        verify('arm9/xulu-bridge.elf', 'XuluDisk.nds')

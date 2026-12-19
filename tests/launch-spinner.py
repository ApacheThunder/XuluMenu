"""Execute the linked ARM9 spinner against a mock libnds map and character bank."""
import struct
import subprocess
import sys
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP)


def check(elf, image, deluxe):
    nm = subprocess.check_output(['arm-none-eabi-nm', elf], text=True)
    symbols = {t[2]: int(t[0], 16) for line in nm.splitlines() if len(t := line.split()) == 3}
    rom = Path(image).read_bytes()
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(0x02000000, 0x1000000)
    off, _, base, size = struct.unpack_from('<4I', rom, 32)
    u.mem_write(base, rom[off:off+size])
    start = symbols['__bss_start__']
    u.mem_write(start, bytes(symbols['__bss_end__']-start))
    vram = 0x06200000
    tiles = vram + (0x18000 if deluxe else 0)
    bg_map = vram + 0x7000
    cell = bg_map + 2*(20*32+28)
    palette = 0x05000400
    ramp = palette + 2*(14*16+1)
    u.mem_map(0x05000000, 0x1000)
    u.mem_write(palette, b'\xaa'*512)
    u.mem_map(vram, 0x20000)
    u.mem_write(vram, b'\xaa' * 0x20000)
    stop = 0x023f0000

    def run(name):
        u.reg_write(UC_ARM_REG_SP, stop-0x100)
        u.reg_write(UC_ARM_REG_LR, stop | 1)
        u.emu_start(symbols['xulu_spinner_'+name] | 1, stop, count=50000)
        assert u.reg_read(UC_ARM_REG_PC) == stop
        return bytes(u.mem_read(ramp,18))

    u.reg_write(UC_ARM_REG_R0, bg_map)
    u.reg_write(UC_ARM_REG_R1, tiles)
    u.reg_write(UC_ARM_REG_R2, palette)
    run('init')
    gfx = tiles + 96*32
    data = bytes(u.mem_read(gfx,128))
    indices = []
    for y in range(16):
        for x in range(16):
            offset = ((y//8)*2+x//8)*32 + y%8*4 + x%8//2
            indices.append((data[offset] >> (4*(x%2))) & 15)
    assert indices.count(0)==148 and all(indices.count(i)==12 for i in range(1,10))
    current = run('step')
    frames = []
    for phase in range(16):
        rgb = struct.unpack('<9H',current)
        assert rgb[8]==0x7cc6
        assert all(rgb[i]==0x7c00+99*((i+phase)%8) for i in range(8))
        frames.append([0x8000|rgb[n-1] if n else 0 for n in indices])
        for _ in range(3):
            assert run('vblank') == current
            assert run('progress') == current
        assert run('vblank') == current
        current = run('progress')
    assert frames[:8]==frames[8:]
    if '--stock' in sys.argv:
        compare_stock(Path(sys.argv[sys.argv.index('--stock')+1]),frames[:8])
    for _ in range(600):
        assert run('vblank') == current
    assert run('progress') != current
    expected = bytearray(b'\xaa' * 0x20000)
    expected[gfx-vram:gfx-vram+128] = data
    for row in range(2):
        at = cell-vram+64*row
        expected[at:at+4] = struct.pack('<HH',0xe060+row*2,0xe061+row*2)
    assert u.mem_read(vram,len(expected)) == expected
    current = bytes(u.mem_read(ramp,18))
    u.mem_write(cell, bytes(2))
    for _ in range(60):
        run('vblank')
        assert run('progress') == current
    custom = struct.pack('<9H',*range(9))
    u.mem_write(0x023d0000,custom)
    u.reg_write(UC_ARM_REG_R0,0x023d0000)
    run('colors')
    assert run('step') == struct.pack('<9H',2,3,4,5,6,7,0,1,8)
    before = ramp-palette
    assert u.mem_read(palette,before)==b'\xaa'*before
    assert u.mem_read(ramp+18,512-before-18)==b'\xaa'*(512-before-18)
    print('PASS',image,'dots, pacing, stall, restart, clear, skin, VRAM and palette bounds')


def compare_stock(path, frames):
    import hashlib
    stock = path.read_bytes()
    assert hashlib.sha256(stock).hexdigest() == 'e6570e7fe26bebb924993853980c5061cdab4b6cc9eb66027324631e53c270a1'
    u = Uc(UC_ARCH_ARM,UC_MODE_ARM)
    u.mem_map(0x02000000,0x400000)
    u.mem_write(0x02000000,stock[512:512+0xcc800])
    for frame in frames:
        u.reg_write(UC_ARM_REG_SP,0x023e0000)
        u.reg_write(UC_ARM_REG_LR,0x023f0000)
        u.emu_start(0x02006548,0x023f0000,count=2000)
        assert u.reg_read(UC_ARM_REG_PC)==0x023f0000
        actual=struct.unpack('<196H',u.mem_read(0x021e2ea8,392))
        assert list(actual)==[frame[y*16+x] for y in range(14) for x in range(14)]
    print('PASS all eight frames match stock XMenu pixel for pixel')


if __name__ == '__main__':
    check(sys.argv[1], sys.argv[2], '--deluxe' in sys.argv[3:])

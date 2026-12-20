"""Test the compiled native loader using a full or aligned trimmed White (Italy) image.
Only the ordinary ARM7 data-copy loop runs after the loader. No save is staged.
"""
from pathlib import Path
from mmap import mmap, ACCESS_READ
import runpy
import subprocess
import sys
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP

here = Path(__file__).parent
native = runpy.run_path(str(here/'native-twl-handoff.py'))
sdk = runpy.run_path(str(here/'sdk5-save-io.py'))
elf, binary, menu, path = map(Path,sys.argv[1:])
symbols = {parts[2]:int(parts[0],16)
           for line in subprocess.check_output(['arm-none-eabi-nm',elf],text=True).splitlines()
           if len(parts:=line.split())==3}
assert __debug__
code,wram = sdk['image'](path)
assert code=='IRAI' and path.stat().st_size in (0x10000000,0x0c460000)
with menu.open('rb') as f:
    mbk = f.read(0x1ac)[0x180:]
with path.open('rb') as f, mmap(f.fileno(),0,access=ACCESS_READ) as rom:
    assert len(mbk)==44 and rom[0x180:0x1ac]==mbk
    loader=binary.read_bytes()
    cpu=native['replay'](loader,symbols,rom)
    native['replay_entries'](loader,symbols,rom)
    assert cpu.mem_read(0x02ffe00c,4)==b'IRAI'
    assert cpu.mem_read(0x02ffe180,44)==mbk
    cpu.reg_write(UC_ARM_REG_SP,0x0380f000)
    cpu.emu_start(0x02380278,0x023802e4,count=2000000)
    assert cpu.reg_read(UC_ARM_REG_PC)==0x023802e4
    assert cpu.mem_read(sdk['WRAM'],len(wram))==wram
    print(f'PASS IRAI {len(rom)/1048576:g} MiB, MBK headers, native staging and entry signals, ordinary ARM7 copy')

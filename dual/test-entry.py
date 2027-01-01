"""Exercise actual ARM startup and Thumb handoff for supported layouts."""
from pathlib import Path
import struct
import subprocess
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC

root=Path(__file__).resolve().parents[1]
engine=(root/'data/dual.bin').read_bytes()
entry=0x023fa000
symbols={p[2]:int(p[0],16) for line in subprocess.check_output(
    ['arm-none-eabi-nm',root/'data/dual.elf'],text=True).splitlines() if len(p:=line.split())==3}
assert symbols['target']==entry+0x6c
for hook in (0x0206f8b4,0x0206f8e0,0x0206f8f0,0x0206f8c4,0x0206f860,0x0206f834):
    length=8
    for damage in range(-1,length):
        u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.mem_map(0x02000000,0x400000)
        u.reg_write(UC_ARM_REG_SP,0x023ff000)
        u.mem_write(entry,engine)
        u.mem_write(entry+0xf00,struct.pack('<III',hook,0x300000,0x340000))
        data=bytearray.fromhex('f0b40a0a0006161c06430220')
        if damage>=0:
            data[damage]^=1
        u.mem_write(hook,bytes(data))
        u.emu_start(entry,0x0208ecdc,count=500)
        if damage>=0:
            assert u.mem_read(hook,len(data))==data
            assert u.mem_read(entry+0xf04,4)==bytes([255])*4
        else:
            assert u.reg_read(UC_ARM_REG_PC)==0x0208ecdc
            assert u.mem_read(hook+length,len(data)-length)==data[length:]
            u.emu_start(hook|1,symbols['issue'],count=4)
            assert u.reg_read(UC_ARM_REG_PC)==symbols['issue']
print('PASS six command entries, adjacent bytes, every signature mismatch')

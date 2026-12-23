"""Exercise the linked DS homebrew save and mapping decisions with no physical writes."""
from pathlib import Path
import struct
import subprocess
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2

nm=subprocess.check_output(['arm-none-eabi-nm','arm9/xulumenu-twl.elf'],text=True)
symbols={f[2]:int(f[0],16) for line in nm.splitlines() if len(f:=line.split())==3}
image=Path('xulumenu.dsi').read_bytes()
offset,_,base,length=struct.unpack_from('<4I',image,32)
stop=0x023ef000

def test(size,save,finish=True):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(0x02000000,0x1000000)
    cpu.mem_write(base,image[offset:offset+length])
    cpu.mem_write(symbols['__dsimode'],b'\0')
    cpu.mem_write(stop+64,b'fat:/small.nds\0')
    calls=[]
    def stub(c,pc,n,name):
        value=0
        if name=='map_file_stat':
            c.mem_write(c.reg_read(UC_ARM_REG_R1)+24,struct.pack('<Q',size))
            value=1
        elif name not in ('puts','xulu_spinner_step'):
            calls.append(name)
            if name=='xulu_finish_pending_native_save': value=int(finish)
            if name=='prepare_b7_map': value=0x300000
            if name=='xulu_homebrew_save':
                assert c.reg_read(UC_ARM_REG_R1)==size
                value=save
        c.reg_write(UC_ARM_REG_R0,value)
        c.reg_write(UC_ARM_REG_PC,c.reg_read(UC_ARM_REG_LR))
    for name in ('map_file_stat','xulu_finish_pending_native_save','prepare_b7_map','xulu_homebrew_save',
                 'puts','launch_prompt','runNdsFile','runNdsFileB7','xulu_spinner_step'):
        addr=symbols[name]
        cpu.hook_add(UC_HOOK_CODE,stub,name,begin=addr,end=addr)
    cpu.reg_write(UC_ARM_REG_R0,stop+64)
    cpu.reg_write(UC_ARM_REG_R1,1)
    cpu.reg_write(UC_ARM_REG_R2,stop+32)
    cpu.reg_write(UC_ARM_REG_SP,stop-32)
    cpu.reg_write(UC_ARM_REG_LR,stop|1)
    cpu.emu_start(symbols['xulu_launch_homebrew']|1,stop,count=10000)
    expected=['xulu_finish_pending_native_save']
    if finish:
        if size>=0x8200: expected.append('prepare_b7_map')
        expected.append('xulu_homebrew_save')
        if save==1: expected.append('runNdsFileB7' if size>=0x8200 else 'runNdsFile')
    if not finish or save==0: expected.append('launch_prompt')
    assert calls==expected and cpu.reg_read(UC_ARM_REG_PC)==stop,(calls,expected)

for size in (0x4000,0x81ff,0x8200,0x20000):
    for result in (0,1,2): test(size,result)
    test(size,1,False)
print('PASS 16 DS homebrew cases including small files, cancelled setup and pending saves')

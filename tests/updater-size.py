"""Test nrioTool packing and the three legacy ARM9 updaters in RAM, without a cart."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP)

ROOT=Path(__file__).resolve().parents[1]
UNIT=0x20000
PACKED=256*515
BASE=0x02000000
DESC,DATA,SCRATCH,END=0x02080000,0x02100000,0x02300000,0x023f0000

def make_packer(nrio, work):
    src=nrio/'arm9/source/udisk'
    helper=work/'pack.c'
    helper.write_text('''#include "update-file.h"
#include "updater.h"
#include <stdlib.h>
#include <string.h>
#include <assert.h>
int main(int argc,char **argv) {
    assert(argc==2);
    FILE *src=fopen(argv[1],"rb"), *out=tmpfile();
    assert(src && out && !fseek(src,0,SEEK_END));
    long n=ftell(src);
    size_t size=udisk_update_file_size(n);
    assert(size && udisk_update_file_size(15*0x20000)==15*256*515);
    assert(!udisk_update_file_size(15*0x20000+1));
    rewind(src);
    assert(udisk_build_update_file(src,out,n,NULL));
    assert(ftell(out)==(long)size);
    rewind(out);
    size_t raw=size/515*512;
    unsigned char *p=malloc(size),*d=malloc(raw),*ref=malloc(raw);
    assert(p && d && ref && fread(p,1,size,out)==size);
    assert(udisk_unpack_payload(p,size,d,raw));
    memset(ref,255,raw);
    rewind(src);
    assert(fread(ref,1,n,src)==(size_t)n && !memcmp(ref,d,raw));
    assert(fwrite(p,1,size,stdout)==size);
    return 0;
}''')
    exe=work/'pack'
    subprocess.run(['cc','-O2','-std=c11','-I',src,helper,src/'update-file.c',src/'payload.c','-o',exe],check=True)
    return exe

def replay(binary, payload, expected, failures, first):
    u=Uc(UC_ARCH_ARM, UC_MODE_ARM)
    u.mem_map(BASE,0x400000)
    u.mem_write(BASE,binary)
    u.mem_write(DESC+0x88,struct.pack('<I',len(payload)))
    attempts=[]
    def host(cpu,pc,size,data):
        addr=pc-BASE
        if addr==0x5b78:
            assert cpu.reg_read(UC_ARM_REG_R0)==515
            cpu.reg_write(UC_ARM_REG_R0,SCRATCH)
        elif addr==0x3d24:
            assert cpu.reg_read(UC_ARM_REG_R1)==DATA and cpu.reg_read(UC_ARM_REG_R2)>=len(payload)
            cpu.mem_write(DATA,payload)
        elif addr==0x42c: cpu.reg_write(UC_ARM_REG_R0,1)
        elif addr==0x614:
            attempts.append((cpu.reg_read(UC_ARM_REG_R0),cpu.reg_read(UC_ARM_REG_R1)))
        elif addr==0x6a4: cpu.reg_write(UC_ARM_REG_R0,int(len(attempts)<=failures))
        elif addr==0x3d8: cpu.reg_write(UC_ARM_REG_R0,0)
        cpu.reg_write(UC_ARM_REG_PC,cpu.reg_read(UC_ARM_REG_LR))
    for a in [0x5b78,0x3d24,0x5210,0x42c,0x614,0x6a4,0x3d8,0xee14]:
        u.hook_add(UC_HOOK_CODE,host,begin=BASE+a,end=BASE+a)
    def run(start,stop):
        u.reg_write(UC_ARM_REG_R0,DESC)
        u.reg_write(UC_ARM_REG_R1,DATA)
        u.reg_write(UC_ARM_REG_SP,END-0x100)
        u.reg_write(UC_ARM_REG_LR,END)
        u.emu_start(BASE+start,stop,count=100_000_000)
        assert u.reg_read(UC_ARM_REG_PC)==stop
    if expected is not None:
        run(0x460,END)
        assert u.reg_read(UC_ARM_REG_R0)==1
        assert u.mem_read(DATA,len(expected))==expected
    # Stop before the updater starts constructing its secondary NAND table.
    run(0x6dc,BASE+0x7a8)
    count=len(payload)//PACKED
    skip=int(bool(failures))
    assert attempts==[(first,DATA)]*failures+[(first+(i+skip)*UNIT,DATA+i*UNIT) for i in range(count)]

def main():
    nrio=Path(sys.argv[1]).resolve()
    rom=(ROOT/'XuluDisk.nds').read_bytes()
    assert 0<len(rom)<=6*UNIT and struct.unpack_from('<II',rom,128)==(len(rom),512)
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        exe=make_packer(nrio,work)
        packed={}
        units=(len(rom)+UNIT-1)//UNIT
        for count in sorted({units,6,7,8,9,15}):
            raw=rom if count==units else rom.ljust((count-1)*UNIT+1,b'\x55')
            f=work/'input'
            f.write_bytes(raw)
            packed[count]=subprocess.check_output([exe,f])
            assert len(packed[count])==count*PACKED
        print('PASS nrioTool round trips 6/7/8/9/15, rejects 15 + 1 byte')
        for file in sorted((ROOT/'XulumenuUpdator').glob('arm9*.bin')):
            binary=file.read_bytes()
            retries=binary[0x794]
            first=0x40000 if file.stem=="arm9_bootleg" else 0x80000
            assert retries in (7,8)
            replay(binary,packed[units],rom.ljust(units*UNIT,b"\xff"),0,first)
            replay(binary,packed[9],None,retries,first)
            print('PASS',file.name,hex(first),'decoded launcher, walked 9 allocations with',retries,'failed attempts on first address')
        print(len(rom),'raw bytes,',len(packed[units]),'packed bytes,',units,'allocations,',units*UNIT-len(rom),'bytes spare')
if __name__=='__main__': main()

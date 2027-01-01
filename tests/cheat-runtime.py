"""Run the linked IRQ wrapper and AR interpreter on disposable virtual RAM."""
from pathlib import Path
import struct
from unicorn import Uc, UC_MODE_ARM, UC_ARCH_ARM
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR

import sys
native = "--dsi" in sys.argv
engine = Path("data/twlarengine.bin" if native else "data/arengine.bin").read_bytes()
assert 0 < len(engine) <= 2048 and len(engine)%2 == 0
start, original = (0x02fd6000 if native else 0x023fb000), 0x037f8100
u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
for base, length in [(0x02000000,0x1000000),(0x037f8000,0x18000),(0x04000000,0x1000)]:
    u.mem_map(base,length)
u.mem_write(start,engine)
def run(lines,keys=0x3ff,irq=1,enabled=1,site=244):
    packet = struct.pack("<III", original,site,len(lines))
    packet += b"".join(struct.pack("<II",a,v) for a,v in lines)
    u.mem_write(start+2048,packet)
    u.mem_write(0x04000210,struct.pack("<II",enabled,irq))
    u.mem_write(0x04000130,struct.pack("<H",keys))
    registers = [UC_ARM_REG_R0+i for i in range(13)]+[UC_ARM_REG_SP, UC_ARM_REG_LR]
    values = list(range(17,30))+[0x0380ff80,0x03801000]
    for reg,v in zip(registers,values): u.reg_write(reg,v)
    u.emu_start(start,original,count=200000)
    assert u.reg_read(UC_ARM_REG_PC)==original
    assert [u.reg_read(reg) for reg in registers]==values
base=0x02010000
def read(n=4): return bytes(u.mem_read(base,n))
button=[(0x94000130,0xfffe0000),(base,0x10203040),(0xd2000000,0)]
run(button)
assert read()==bytes(4)
run(button,0x3fe,2)
assert read()==bytes(4)
run(button,0x3fe)
assert read()==bytes.fromhex("40302010")
run([(0x52010000,0x10203040),(0x12010002,0xabcd),(0x22010000,0xaf)])
assert read()==bytes.fromhex("af30cdab")
run([(0xd3000000,base),(0xd5000000,0),(0xc0000000,3),(0xd4000000,1),(0xd8000000,0),(0xd2000000,0)])
assert read()==bytes([1,2,3,4])
run([(0xe2010000,5),(0xdeadbeef,0x55),(0xd3000000,base),(0xf2010005,5)])
assert read(10)==bytes.fromhex("efbeadde55")*2
run([(base,base+4),(0xb2010000,0),(0x20000000,123)])
assert read(5)[4]==123
run([(0xd9000000,base),(0xd4000000,1),(0xd6000000,base)])
assert read()==struct.pack("<I",base+5)
for bad in (0x02fd4000,0x02fd6000,0x04000130,0x023fb000,0x02380000,0x02000001,0x00000000):
    run([(bad,0),(base,99)])
    assert read()==struct.pack("<I",base+5)
assert u.mem_read(start,len(engine))==engine
print("PASS VBlank gating, register preservation, AR writes, conditions, pointer, loop, copy and bounds")

for irq in [8,0x40000,0x40008]:
    run([(base,99)],irq=irq,enabled=irq)
    assert read()==struct.pack("<I",base+5)

hook=0x0206f8b4
for addr in [0x02004940,0x0200495c,0x02004980,0x02004a00,0x02004d3c,hook,hook+4]:
    for lines in [[(addr,123)],[(0xd3000000,addr),(0xd5000000,1),(0xd6000000,0)],
                  [(0xe0000000|addr-1,4),(0xffffffff,0)],
                  [(0xd3000000,base),(0xf0000000|addr,4)]]:
        old=bytes(u.mem_read(addr-1,5))
        run(lines,site=hook)
        assert bytes(u.mem_read(addr-1,5))==old
run([(base,222)],site=hook)
assert read()==struct.pack("<I",222)
print("PASS dual-map protected ranges, including pointer and spanning writes")

for timer,expected in [(10,0),(3,1)]:
    u.mem_write(0x04000100,struct.pack("<H",timer))
    u.mem_write(base,bytes(4))
    run([(0x74000100,5),(base,1),(0xd2000000,0)])
    assert read()==struct.pack("<I",expected)
    run([(0x14000100,123)])
    assert bytes(u.mem_read(0x04000100,2))==struct.pack("<H",timer)
print("PASS Timer 0 condition reads and write refusal")

# Reserved storage is never an ordinary code destination. Only a DS
# record with the dedicated metadata and a matching game word may use it.
site=0x020009f8
target=0x023ff100
test=bytes(range(76))
slot=start+2048+12+96*8
u.mem_write(slot-8,struct.pack('<II',0x41504c42,76)+test)
u.mem_write(target-4,b'Z'*84)
lines=[(0x50000000|site,7),(site,9),(0xd2000000,0)]
u.mem_write(site,struct.pack('<I',4))
run(lines)
assert bytes(u.mem_read(target-4,84))==b'Z'*84
u.mem_write(site,struct.pack('<I',7))
run(lines,site=0x10c)
assert bytes(u.mem_read(target-4,84))==b'Z'*84
u.mem_write(site,struct.pack('<I',7))
run(lines)
assert bytes(u.mem_read(target-4,84))==(b'Z'*84 if native else b'ZZZZ'+test+b'ZZZZ')
assert bytes(u.mem_read(site,4))==struct.pack('<I',9)
run([(target,123)])
assert bytes(u.mem_read(target,4))==(b'ZZZZ' if native else test[:4])
print("PASS guarded helper placement, boundaries and ordinary code isolation")

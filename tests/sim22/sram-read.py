"""Run XMenu's SRAM copy loop with FIFO registers, not a memcpy override."""
from unicorn import *
from unicorn.arm_const import *
from pathlib import Path
import struct,sys,zlib,random
worker=Path(sys.argv[1]).read_bytes()[0x891d8:0x891d8+0x1960]
assert zlib.crc32(worker)==0x8c36de51
stored=Path(sys.argv[2]).read_bytes()[540672:]
assert len(stored)==262144 and stored[9:11]==b'hi' and stored[-4:]==b'end!'
base=0x027fce00
def run(fixed):
 u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
 for addr in (0x027f0000,0x03800000,0x04000000,0x04100000):u.mem_map(addr,65536)
 u.mem_write(base,worker)
 assert worker[0x9f0:0x9f2]==b'\x23\x1c'
 if fixed:u.mem_write(base+0x9f0,b'\x13\x19')
 import sram_fifo
 mem=bytearray(stored)
 sram_fifo.attach(u,mem)
 def sample(off,n,fill):
  dst=0x3801000
  u.mem_write(dst-4,bytes([fill])*(n+8))
  for reg,val in [(UC_ARM_REG_R0,off),(UC_ARM_REG_R1,dst),(UC_ARM_REG_R2,n),(UC_ARM_REG_SP,0x380f000),(UC_ARM_REG_LR,0x3808001)]:u.reg_write(reg,val)
  u.emu_start(base+0x9c5,0x3808000,count=100000)
  assert u.reg_read(UC_ARM_REG_PC)==0x3808000
  out=bytes(u.mem_read(dst-4,n+8))
  assert out[:4]==out[-4:]==bytes([fill])*4
  return out[4:-4]
 for fill in (0,165):
  got=[sample(off,n,fill) for off,n in ((0,4),(9,2),(0x3fffc,4))]
  print('fixed' if fixed else 'stock',fill,[s.hex() for s in got])
  assert got==[b'TEST',b'hi' if fixed else bytes([fill])*2,b'end!' if fixed else bytes([fill])*4]
 if fixed:
  mem[:]=random.Random(33).randbytes(262144)
  cases=[(i,1+i%17) for i in range(256)]+[(i,n) for i in (0,1,9,128,252,255) for n in (0,1,4,128,255,256,257,512,1024)]
  for i,n in cases:assert sample(i,n,165)==mem[i:i+n],(i,n)
  print(len(cases),'guarded reads passed')
run(False);run(True)

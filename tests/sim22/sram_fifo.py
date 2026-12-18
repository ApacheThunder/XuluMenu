"""Emulate the card register boundary for SRAM read commands."""
from unicorn import UC_HOOK_MEM_WRITE,UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_PC
import struct

def attach(u,mem):
 fifo=[]
 def command(u,a,p,n,v,_):
  nonlocal fifo
  if not 0x027fd674 <= u.reg_read(UC_ARM_REG_PC) < 0x027fd708:return
  cmd=u.mem_read(0x40001a8,8)
  if cmd[0]==193:
   assert cmd[1:5] in (b'\r\0\0\0',b'\r!\0\0')
   fifo=[b'\0'*4]
  else:
   assert cmd[0]==0 and v==0xa9180000
   off=(int.from_bytes(cmd[1:5],'big')-0x8000000)//2
   assert 0<=off<=0x3ff00 and off%256==0
   fifo=[bytes([mem[i],255,mem[i+1],255]) for i in range(off+254,off-1,-2)]
 def read(u,a,p,n,v,_):
  if not 0x027fd674 <= u.reg_read(UC_ARM_REG_PC) < 0x027fd708:return
  u.mem_write(p,struct.pack('<I',0x80800000 if fifo else 0) if p==0x40001a4 else fifo.pop())
 u.hook_add(UC_HOOK_MEM_WRITE,command,begin=0x40001a4,end=0x40001a4)
 for p in (0x40001a4,0x4100010):u.hook_add(UC_HOOK_MEM_READ,read,begin=p,end=p)

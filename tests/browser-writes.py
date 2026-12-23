"""Exercise the linked DSi browser gate, with FAT operations backed by RAM."""
from pathlib import Path
import struct,subprocess
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)
nm=subprocess.check_output(["arm-none-eabi-nm","arm9/xulumenu-twl.elf"],text=True)
sym={t[2]:int(t[0],16) for l in nm.splitlines() if len(t:=l.split())==3}
image=Path("xulumenu.dsi").read_bytes()
offset,_,base,size=struct.unpack_from("<4I",image,32)
cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
cpu.mem_map(0x02000000,0x1000000)
cpu.mem_write(base,image[offset:offset+size])
start=sym["__bss_start__"]
cpu.mem_write(start,bytes(sym["__bss_end__"]-start))
stop,err=0x023f0000,0x023e0000
gate=sym["save_writes_enabled"]
# Use the linked newlib remove/unlink wrappers and libfat device table.
# Mock only the device lookup and actual on-disk unlink. In particular the
# real rmdir slot is null and must never be needed to rotate a file.
cpu.mem_write(sym["devoptab_list"]+12,struct.pack("<I",sym["dotab_fat"]))
files={}
unlinks=[]
opened=""
failure=""
writes=0

def string(at):
    return bytes(cpu.mem_read(at,512)).split(b"\0",1)[0]

def hook(u,pc,size,name):
    global cursor,opened,writes
    a,b,c,d=[u.reg_read(i) for i in (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3)]
    result=0
    if name not in ("__errno","snprintf"):
        assert u.mem_read(gate,1)==b'\1',name
    if name in ("__errno","__getreent"): result=err
    elif name=="FindDevice": result=3
    elif name=="mkdir": pass
    elif name=="fopen":
        opened=string(a)
        mode=string(b)
        cursor=0
        if mode==b"wb": files[opened]=b""
        assert opened in files
        result=1
    elif name=="snprintf":
        fmt=string(c)
        if fmt.count(b'%')==1: text=fmt%string(d)
        else:
            other=struct.unpack("<I",u.mem_read(u.reg_read(UC_ARM_REG_SP),4))[0]
            text=fmt%(string(d),other)
        assert len(text)<b
        u.mem_write(a,text+b'\0')
        result=len(text)
    elif name=="fwrite":
        if failure!="write":
            files[opened]+=bytes(u.mem_read(a,b*c))
            result=c
    elif name=="fread":
        data=files[opened][cursor:cursor+b*c]
        if cursor==0 and opened.endswith(failure.encode()) and failure: data=b'!'+data[1:]
        u.mem_write(a,data)
        cursor+=len(data)
        result=len(data)//b
    elif name=="fgetc": result=-1 if cursor==len(files[opened]) else 0
    elif name in ("stat","_FAT_unlink_r"):
        path=string(a if name=="stat" else b)
        if name=="_FAT_unlink_r": unlinks.append(path)
        if path not in files:
            u.mem_write(err,struct.pack("<I",2))
            result=-1
        elif name=="_FAT_unlink_r":
            if failure=="unlink":
                u.mem_write(err,struct.pack("<I",5))
                result=-1
            else: del files[path]
        else: u.mem_write(b+8,struct.pack("<I",0x8000))
    elif name=="rename":
        src,dst=string(a),string(b)
        assert src in files and dst not in files
        if failure=="publish" and src.endswith(b".CNW"): result=-1
        else: files[dst]=files.pop(src)
    elif name=="DLDI_WriteSectors":
        writes+=1
        result=1
    elif name=="fiprintf": result=1
    elif name not in ("fclose","ferror"): raise AssertionError(name)
    u.reg_write(UC_ARM_REG_R0,result&0xffffffff)
    u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))

for name in ('__errno','mkdir','fopen','fclose','fwrite','fread','ferror','fgetc','snprintf',
             'stat','_FAT_unlink_r','__getreent','FindDevice','rename','DLDI_WriteSectors','fiprintf'):
    cpu.hook_add(UC_HOOK_CODE,hook,name,begin=sym[name],end=sym[name])

def run(name,arg=0):
    cpu.reg_write(UC_ARM_REG_R0,arg)
    cpu.reg_write(UC_ARM_REG_SP,stop-0x100)
    cpu.reg_write(UC_ARM_REG_LR,stop|1)
    cpu.emu_start(sym[name]|1,stop,count=100000)
    assert cpu.reg_read(UC_ARM_REG_PC)==stop
    return cpu.reg_read(UC_ARM_REG_R0)

store="_ZN7browser10storeStateEb"
primary=b'fat:/DSYSTEM/XULU.INI'
assert not run("write_twl_save_sectors") and not writes
assert run(store,1)
previous=files[primary]
assert b"SaveDetails=0\n" in previous
cpu.mem_write(sym["_ZN7browser5prefsE"]+7*4,struct.pack("<I",1))
assert run(store,1) and not unlinks
backup=b'fat:/DSYSTEM/XULU.CBK'
assert files[backup]==previous and b"SaveDetails=1\n" in files[primary]
previous=files[primary]
failure="unlink"
assert not run(store,1) and files[primary]==previous
assert string(run("_ZN7browser10stateErrorEv"))==b"Cannot rotate DSYSTEM backup."
assert unlinks==[backup] and b"SaveDetails=0\n" in files[backup]
failure=""
assert b"Volume=4\n" in previous
cpu.mem_write(sym["_ZN7browser5prefsE"],struct.pack("<I",2))
for failure in ("write",".CNW","publish",".INI"):
    assert not run(store,1),failure
    assert files[primary]==previous and not run("write_twl_save_sectors") and not writes
failure=""
assert run(store,1) and b"Volume=2\n" in files[primary]
assert files[b"fat:/DSYSTEM/XULU.CBK"]==previous
assert run(store,0) and b"fat:/DSYSTEM/XULU.LST" in files
unlinks.clear()
assert run(store,0) and not unlinks
assert run(store,0) and unlinks==[b"fat:/DSYSTEM/XULU.LBK"]
print("PASS second-save SaveDetails=1, missing backups, library rotation, real unlink errors")
cpu.mem_write(sym["_ZN7browser5prefsE"]+24,struct.pack("<I",1))
cpu.mem_write(err+8,b"game.nds\0")
run("_ZN7browser10traceStartEPKc",err+8)
assert not run("write_twl_save_sectors")
run("_ZN7browser11traceFinishEv")
assert not run("write_twl_save_sectors")
assert run("xulu_browser_writes",1)==0
assert run("write_twl_save_sectors")==1 and writes==1
assert run(store,1) and run("xulu_browser_writes",0)==1
assert not run("write_twl_save_sectors")
print("PASS linked DSi write gate, first save, replace, write/verify/rename failures, rollback, library and log")

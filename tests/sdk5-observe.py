"""Exercise the passive observer at real ARM7 instruction addresses in Unicorn."""
from pathlib import Path
import runpy
from struct import pack
import sys

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
import sdk5_observe as probe

sdk = runpy.run_path(str(root/'tests/sdk5-save-io.py'))


def reject(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError('Invalid sample accepted')


def check(program,arm):
    game = sdk['Replay'](program)
    u = game.cpu
    u.mem_map(0x02e80000,0x50000)
    u.mem_map(0x027f0000,0x10000)
    u.mem_write(0x02380000,arm)
    u.mem_write(0x02e80004,b'ABCDEFGH')
    u.reg_write(UC_ARM_REG_SP,0x0380f000)
    trace = []

    def capture(cpu,pc,size,ctx):
        trace.append(probe.observe(pc,cpu.mem_read))

    for addr in (probe.BEFORE,probe.DISPATCH,*probe.ROUTINES.values()):
        u.hook_add(UC_HOOK_CODE,capture,begin=addr,end=addr)

    def replay(dst):
        trace.clear()
        u.mem_write(probe.TABLE,pack('<8I',0x02200000,4,0,4,dst,4,0,4))
        u.emu_start(probe.BEFORE,probe.AFTER,count=1000)
        assert u.reg_read(UC_ARM_REG_PC)==probe.AFTER and len(trace)==1
        after = probe.observe(probe.AFTER,u.mem_read)
        assert trace[0]['handlers_match'] and trace[0]['dispatcher_match']
        return trace[0]['records'][1],after

    rec,after = replay(0x02200010)
    assert not rec['copy_hits'] and not rec['zero_hits']
    assert after['handlers_match'] and after['dispatcher_match']
    assert 'command' not in after
    assert after['worker_crc32']=='d8f49994' and not after['flag_nonzero']
    u.mem_write(0x027fce00,b'test')
    u.mem_write(0x027ffe7c,pack('<I',1))
    busy = probe.observe(probe.AFTER,u.mem_read)
    assert busy['worker_crc32']!=after['worker_crc32']
    assert busy['flag_nonzero'] and not busy['ready_marker']
    for cmd in (6,7,8,9,11,12,15):
        trace.clear()
        if cmd in (7,8,9):
            game.run(cmd,0,4,b'test')
        elif cmd==6:
            game.run(cmd,0,4)
        else:
            game.run(cmd,0,{11:65536,12:0,15:4096}[cmd])
        assert [r['command'] for r in trace]==[cmd,cmd]
        assert [r['at_matching_handler'] for r in trace]==[False,True]

    # Negative controls run only in disposable emulator RAM. Stop before
    # any modified instruction can execute.
    rec,after = replay(probe.DISPATCH-4)
    assert rec['copy_hits']==['handlers'] and rec['zero_hits']==['dispatcher']
    assert not after['handlers_match'] and not after['dispatcher_match']
    assert 'command' not in probe.observe(probe.DISPATCH,u.mem_read)


if __name__=='__main__':
    assert __debug__ and len(sys.argv)>1
    reject(lambda: probe.observe(0,lambda *_: sys.exit('unexpected read')))
    reject(lambda: probe.observe(probe.AFTER,lambda *_: b''))
    for raw in (bytes(31),bytes(32),b'\xff'*32,
                pack('<4I',0x02000000,0x50000,0,0)*2,
                pack('<4I',0x02fffffc,4,0,4)*2):
        reject(lambda: probe.records(raw))
    live = probe.records(pack('<8I',0x03000000,0x1f340,0,0x11104,
                              0x02f88000,0x27d94,0,0x23f60))
    assert all(not r['copy_hits'] and not r['zero_hits'] for r in live)
    reject(lambda: probe.records(pack('<4I',0x0303fffc,4,0,4)*2))
    for name,addr in [('worker',0x027fce00),('ready',0x027ffe7c),('state',0x0380b7c0)]:
        rec = probe.records(pack('<4I',addr-4,4,0,4)*2)[0]
        assert rec['zero_hits']==[name] and not rec['copy_hits']
    for filename in sys.argv[1:]:
        code,arm = sdk['arm_image'](Path(filename))
        _,program = sdk['image'](Path(filename))
        check(program,arm)
        print('PASS',code,'synthetic DSi records, seven dispatcher/handler pairs, overwrite detection')

"""Passive ARM7 observer for IRBO, IRAO, IREO and IRDO revision 0.

In a Python-enabled GDB attached to a paused ARM7 emulator, source this file
and run xulu-observe at 0x02380300 (before the DSi copy), 0x02380344 (after
the loop or a skipped pass), then at dispatch or a handler. Use emulator
execution stops. This command never sets breakpoints or resumes execution.
Only a series of stops in the same boot can establish execution order.
"""
from struct import unpack, iter_unpack
from zlib import crc32

BEFORE, AFTER = 0x02380300, 0x02380344
DISPATCH = 0x03807430
TABLE = 0x02ec70d8
ROUTINES = {2:0x03806de8, 6:0x03806e40, 7:0x03806f64, 8:0x03806eac,
            9:0x0380701c, 11:0x038070a4, 12:0x038071dc, 15:0x03807140}
PROTECTED = (
    ('handlers',0x03806a34,DISPATCH),
    ('dispatcher',DISPATCH,0x038075a8),
    ('state',0x0380b7c0,0x0380bcc8),
    ('worker',0x027fce00,0x027fee00),
    ('ready',0x027ffe7c,0x027ffe80),
)


def overlaps(dst, size):
    return [name for name,a,b in PROTECTED if size and dst<b and a<dst+size]


def records(raw):
    if len(raw)!=32:
        raise ValueError('Expected two 16-byte records')
    remaining = TABLE-0x02e80004
    result = []
    for dst,n,_,zeros in iter_unpack('<4I',raw):
        end = dst+n+zeros
        remaining -= n
        # Restrict this diagnostic to known RAM windows. Unrecognized
        # layouts are inconclusive. Never dereference a record destination.
        if (remaining<0 or (dst|n|zeros)&3 or not any(
                lo<=dst<hi and end<=hi for lo,hi in
                ((0x02000000,0x03000000),(0x03000000,0x03040000),
                 (0x037f8000,0x03810000)))):
            raise ValueError('Unrecognized DSi record layout')
        result.append(dict(destination=hex(dst),copy=n,zero=zeros,
                           copy_hits=overlaps(dst,n),zero_hits=overlaps(dst+n,zeros)))
    return result


def observe(pc, read):
    if pc not in (BEFORE,AFTER,DISPATCH,*ROUTINES.values()):
        raise ValueError('Pause at an ARM7 observation point')

    def get(address,size):
        data = bytes(read(address,size))
        if len(data)!=size:
            raise ValueError('Incomplete memory read')
        return data

    result = dict(pc=hex(pc))
    for (name,lo,hi),expected in zip(PROTECTED,(0x035290c5,0x6fd025a4)):
        result[name+'_match'] = crc32(get(lo,hi-lo))==expected
    # These DS addresses are also used by the game in DSi mode.
    # Neither a blank snapshot nor an absent marker establishes free RAM.
    flag = get(0x027ffe7c,4)
    result['ready_marker'] = flag==bytes.fromhex('8899aa55')
    result['flag_nonzero'] = any(flag)
    result['worker_crc32'] = f"{crc32(get(0x027fce00,0x2000)):08x}"
    if pc==BEFORE:
        result['records'] = records(get(TABLE,32))
    elif pc!=AFTER and result['dispatcher_match'] and result['handlers_match']:
        cmd, = unpack('<I',get(0x0380bca8,4))
        result['command'] = cmd
        result['at_matching_handler'] = ROUTINES.get(cmd)==pc
    return result


try:
    import gdb
except ImportError:
    gdb = None

if gdb is not None:
    import json

    class ObserveCommand(gdb.Command):
        """Inspect SDK5 save code and startup records on a paused ARM7 thread."""
        def __init__(self):
            super().__init__('xulu-observe',gdb.COMMAND_USER)

        def invoke(self,args,from_tty):
            self.dont_repeat()
            if args.strip() or not gdb.selected_thread() or not gdb.selected_thread().is_stopped():
                raise gdb.GdbError('Select a paused ARM7 thread and run xulu-observe')
            try:
                pc = int(gdb.newest_frame().pc())
                data = observe(pc,gdb.selected_inferior().read_memory)
            except ValueError as exc:
                raise gdb.GdbError(str(exc)) from exc
            gdb.write(json.dumps(data,sort_keys=True)+'\n')

    ObserveCommand()

"""Synthetic save checks. No game or personal save required."""
import sys
import struct
from binascii import crc_hqx
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from snapshot_audit import compare_diamond, diamond_info, HALF, SIZE, city
from pair_audit import CITY


def general(counter, seconds, trainer=1):
    data = bytearray(HALF)
    data[0x74] = trainer
    data[0x89] = seconds
    at = 0xc100-20
    struct.pack_into("<IIIIHH",data,at,1,counter,0xc100,0x20060623,0,crc_hqx(data[:at],0xffff))
    return bytes(data)


old, new = general(1,15), general(2,30)
disk = old + b"\xff"*HALF
assert compare_diamond(disk,new).startswith("Possible newer")
assert compare_diamond(disk,old).startswith("SRAM matches")
assert compare_diamond(new+old,general(1,20)).startswith("Freshness unresolved")
assert compare_diamond(disk,general(2,30,2)).startswith("Trainer")
assert not diamond_info(bytes(SIZE)) and not diamond_info(b"\xff"*SIZE)
assert not diamond_info(b"x"+new[1:]) and not diamond_info(new[:-1])
assert not diamond_info(general(3,61))
for value in (1,2):
    buf = bytearray(SIZE)
    buf[:8] = b"SimCity\0"
    buf[16] = 6
    for _,start,end in CITY:
        buf[start+9] = value
        struct.pack_into("<Q",buf,start,sum(buf[start+8:end]))
    assert set(city(buf).values())=={"match"}
    for name,start,end in CITY:
        buf[end-1] ^= 1
        assert city(buf)[name].startswith("mismatch")
        buf[end-1] ^= 1
assert 'format' in city(bytes(SIZE))
print("PASS Diamond and SimCity profile and Freeplay diagnostics")

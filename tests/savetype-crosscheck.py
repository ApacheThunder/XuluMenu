"""Synthetic checks, optionally replay archived database and reference files."""
import re
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import savetype_crosscheck as cross

row = ('TEST', 1, 1, 2, '', 'default', 'candidate')
wood = cross.sizes(struct.pack('<4s4B', b'TEST', 13, 2, 1, 0), True)
ace = cross.sizes(struct.pack('<12s4sHB', b'Test game', b'TEST', 123, 2), False)
assert cross.classify(row, wood, ace)[-2:] == ('both match', 'review for hardware')
assert cross.classify(row, {}, {})[-2] == 'insufficient data'
assert cross.classify(row, wood, {})[-1] == 'hold'
assert cross.classify(row, wood, {'TEST': {None}})[-2] == 'unknown size'
assert cross.classify(row, wood, {'TEST': {8192}})[-2] == 'disagreement'
assert cross.classify(row, wood, {'TEST': {512, 8192}})[-2] == 'mixed records'
assert cross.classify(('TEST', 2, 2, 1, '1', 'cart', 'conflict'),
                      {'TEST': {8192}}, {'TEST': {65536}})[-2] == 'selector only'
with TemporaryDirectory() as tmp:
    (Path(tmp)/'savesize.bin').write_bytes(bytes(8))
    try:
        cross.read_reference(Path(tmp), 'savesize.bin')
    except ValueError:
        pass
    else:
        raise AssertionError('Unrecognized reference accepted')
from savetype_audit import NATIVE
entries = (NATIVE / 'save-types.inc').read_text()
keys = re.findall(r'\{0x([a-fA-F0-9]{8})u,', entries)
assert keys == sorted(set(keys))
added = {}
for key, value, label in re.findall(r'\{0x([a-fA-F0-9]{8})u, ([13])\}, /\* (....) cross-check', entries):
    assert bytes.fromhex(key).decode() == label
    added[label] = int(value)
assert len(added) == 288 and list(added.values()).count(1) == 232
print('PASS format, capacity, sorted fallback table and review guards')
if len(sys.argv) > 1:
    data = Path(sys.argv[1]).read_bytes()
    rom, w, a = (cross.read_reference(Path(sys.argv[2]), n) for n in cross.FILES)
    pairs = cross.sizes(w, True), cross.sizes(a, False)
    results = [cross.classify(r, *pairs) for r in cross.audit(cross.parse_db(data), cross.parse_list(rom.decode()))]
    verified = {r[0]: r[2] for r in results if r[0] in added and r[-2] == 'both match'}
    assert verified == added
    assert all(r[3] == added[r[0]] for r in results if r[0] in added and r[5] != 'cart')
    print('PASS all 288 fallback capacities match the pinned sources')

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
from library_review import FIELDS, compare, review


def check(*lines):
    return review(io.StringIO(','.join(FIELDS)+'\n'+'\n'.join(lines)))


assert not check()
for code in ('IREO','IRDO','IREF','IRDF','IREI','IRDI','VDEE','V2GV'):
    assert check(f'{code},0,2,0001,-,0')[0][3]==4
    assert check(f'{code},0,2,0001,2,0')[0][3]==2
assert check('A2HE,0,0,FFFF,-,0')[0][3:6] == (1, '4 Kbit EEPROM', 'DB+288')
assert check('A2HP,0,0,FFFF,-,0')[0][3] == 3
assert check('A2HE,0,2,0001,0,0')[0][3] == 0
assert check('A2HE,0,2,0001,1,1')[0][3] == 4
assert check('AZEJ,1,2,0001,0,0')[0][3] == 4
assert check('ADAE,13,0,0001,3,0')[0][-1] == 'yes'
assert check('ADAE,14,0,0001,3,0')[0][-1] == 'no'
assert len(check('ADAE,13,0,0001,3,0','ADAE,13,0,0002,3,1')) == 2
for bad in ('BAD', 'ADAE,256,0,0001,3,0', 'ADAE,0,0,0001,6,0', '=123,0,2,1234,0,0'):
    try:
        check(bad)
    except ValueError:
        continue
    raise AssertionError(bad)
print('PASS offline DS library defaults, marker, overrides, revisions and malformed reports')

row = check('VPFV,0,2,2C05,-,0')[0]
small = {'VPFV': {512}}
regular = {'VPFV': {8192}}
assert compare(row, {}, {}, {})[-1] == 'unlisted'
assert compare(row, small, {}, {})[-1] == 'single source'
assert compare(row, small, small, {})[-1] == 'review selector'
assert compare(row, regular, regular, {})[-1] == 'consistent'
assert compare(row, regular, regular, small)[-1] == 'references differ'
assert compare(row, {'VPFV': {None}}, {}, {})[-1] == 'unmapped'
assert compare(row, small, {'VPFV': {512,8192}}, {})[-1] == 'references differ'
print('PASS save capacity agreement, mismatch and incomplete references')

from library_review import EXTRA
def expanded(line):
    return review(io.StringIO(','.join(FIELDS+EXTRA)+'\n'+line),detailed=True)[0]
v=expanded('VC2E,0,2,FF65,1,1,missing,blank,1,1,0')
assert v[3]==4 and 'marker overrides' in v[-1] and 'conflicting' in v[-1]
assert 'invalid marker' in expanded('TEST,0,0,ABCD,-,0,-,-,-,0,1')[-1]
for row in ('TEST,0,3,0000,-,0,present,present,1,0,0','TEST,0,2,0000,-,1,blank,broken,0,0,1'):
    try: expanded(row)
    except ValueError: continue
    raise AssertionError(row)
print('PASS extended report, duplicate conflicts, marker override and malformed evidence')

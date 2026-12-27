"""Verify the pinned review against the compiled selector. ROM inputs are optional."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'tools'))
import sdk5_save_review as check

records = list(check.profiles().values())
choices = {r['code']:check.SELECTOR[int(r['reference_bytes'])] for r in records}
assert len(records)==50 and len(choices)==49
db = check.ROW.pack(b'TEST', 1) + check.ROW.pack((0xfeefab01).to_bytes(4,'little'),0x480000)
db += check.ROW.pack((0xfeefab02).to_bytes(4,'little'),0x500000)
ordinary = {code for code, value in choices.items() if value!=4}
assert len(ordinary)==47 and set(choices)-ordinary=={'V2GV','VDEE'}
rows = [(0,code,0,0,v,'candidate') for code,v in choices.items()]
if len(sys.argv)>1:
    rows=check.review(list(map(Path,sys.argv[1:])),db)
    assert {r[1] for r in rows if r[1]}==set(choices)
    assert all(r[-1]=='separate 4 Mbit review' for r in rows if r[4]==4)
result=check.preview(db,rows,ordinary)
assert result.startswith(db) and len(result)==len(db)+8*47
for code in ('VDEE','V2GV','TEST','ZZZZ'):
    try:
        check.preview(db,rows,{code})
    except ValueError:
        pass
    else:
        raise AssertionError(code)
try:
    check.preview(result,rows,ordinary)
except ValueError:
    pass
else:
    raise AssertionError('Duplicate preview allowed')
with TemporaryDirectory() as tmp:
    d=Path(tmp)
    folder=d/'fat:/dsystem'
    folder.mkdir(parents=True)
    (folder/'savetype.sdb').write_bytes(result)
    native=root/'arm9/source/native'
    (d/'lookup.c').write_text('''
#include "save-type.h"
#include <stdio.h>
int main(void) {
    uint8_t id[4];
    while (fread(id,1,4,stdin)==4)
        putchar(xulu_launch_selector("local.nds",id));
    return 0;
}
''')
    subprocess.run([os.environ.get('CC','cc'),'-O2','-I',native,native/'save-type.c',
                    'lookup.c','-o','lookup'],cwd=d,check=True)
    def lookup():
        return subprocess.check_output(['./lookup'],cwd=d,input=''.join(choices).encode())
    assert lookup()==bytes(choices[c] if c in ordinary else 2 for c in choices)
    (d/'local.4MB').touch()
    assert lookup()==bytes([4])*len(choices)
print('PASS 47 ordinary ID previews, two banked exclusions, existing rows and marker precedence')

"""Replay all eligible previews on disposable copies; never modify the input database."""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tools'))
from save_review_plan import plan,preview
from savetype_audit import parse_db

scan,db,refs=map(Path,sys.argv[1:])
original=db.read_bytes()
with scan.open(newline='') as f:
    pairs=list(plan(csv.DictReader(f),original,refs))
chosen={r[0]:r[3] for r,_ in pairs if r[-1]=='optional preview'}
allowed=[r for info,r in pairs if info[-1]=='optional preview']
assert chosen and set(chosen.values())<={1,3}
copy=preview(original,allowed,set(chosen))
assert copy.startswith(original) and len(copy)==len(original)+8*len(chosen)
existing=parse_db(original)
assert not set(existing).intersection(chosen)
for info,_ in pairs:
    if info[-1]!='optional preview':
        try: preview(original,allowed,{info[0]})
        except ValueError: continue
        raise AssertionError(info)
with tempfile.TemporaryDirectory() as work:
    path=Path(work)
    folder=path/'fat:/dsystem'
    folder.mkdir(parents=True)
    (folder/'savetype.sdb').write_bytes(copy)
    src=root/'arm9/source/native'
    (path/'lookup.c').write_text('''
#include <stdio.h>
#include "save-type.h"
int main(void){
    uint8_t id[4];
    while(fread(id,1,4,stdin)==4) putchar(xulu_save_type(id));
    return ferror(stdin);
}
''')
    subprocess.run([os.environ.get('CC','cc'),'-O2','-I',src,src/'save-type.c','lookup.c','-o','lookup'],cwd=path,check=True)
    result=subprocess.check_output(['./lookup'],input=''.join(chosen).encode(),cwd=path)
    assert result==bytes(chosen.values())
assert db.read_bytes()==original
print('PASS',len(chosen),'eligible IDs; original database preserved, held IDs excluded')

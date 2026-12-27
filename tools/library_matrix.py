"""Scan DS backups read-only and replay selectors in linked menu builds."""
import argparse
from collections import Counter
import csv
from functools import lru_cache
import io
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

from library_review import review, crosscheck, FIELDS
from savetype_audit import parse_db

ROOT=Path(__file__).resolve().parents[1]


def crc16(data):
    c=65535
    for b in data:
        c ^= b
        for _ in range(8):
            c=(c>>1) ^ (0xa001 if c&1 else 0)
    return c


@lru_cache(maxsize=4)
def sidecars(directory):
    names={}
    for f in directory.iterdir():
        if f.suffix.lower() in ('.sav','.4mb'):
            names.setdefault(f.name.casefold(),[]).append(f)
    return names


def inspect(path,games):
    size=path.stat().st_size
    with path.open('rb') as f:
        h=f.read(512)
    if (len(h)!=512 or h[18] not in (0,2,3) or h[16:18]==b'00' or h[12:16]==b'PASS' or
        any(not (65<=x<=90 or 48<=x<=57) for x in h[12:18]) or
        crc16(h[192:348])!=0xcf56 or crc16(h[:350])!=int.from_bytes(h[350:352],'little')):
        return None
    code=h[12:16].decode()
    entries=games.get(code,[])
    notes=[]
    if len(set(entries))>1:
        notes.append('database conflict')
    files=sidecars(path.parent)
    markers=files.get(path.with_suffix('.4MB').name.casefold(),[])
    flag=len(markers)==1 and markers[0].is_file() and markers[0].stat().st_size==0
    if markers and not flag:
        notes.append('invalid or ambiguous marker')
    if flag and entries and entries[0]!=4:
        notes.append('marker overrides database')
    saves=files.get(path.with_suffix('.SAV').name.casefold(),[])
    if len(saves)>1:
        notes.append('ambiguous save')
    saved=saves[0].stat().st_size if len(saves)==1 and saves[0].is_file() else None
    ok=True
    for off in (32,48):
        pos,entry,dest,n=struct.unpack_from('<4I',h,off)
        ok &= pos>=512 and pos+n<=size and dest<=entry<dest+n
    row=(code,h[30],h[18],f'{int.from_bytes(h[350:352],"little"):04X}',entries[0] if entries else '-',int(flag))
    route=('NAND save' if any(h[150:152]) else 'DSi only' if h[18]==3 else
           'invalid DS ranges' if not ok else 'large map review' if size>256*1024**2 else 'DS ranges OK')
    return row,notes,saved,route


def scan(paths,audit,db,refs,linked):
    games=parse_db(db) if db else {}
    for start in range(0,len(paths),128):
        batch=paths[start:start+128]
        raw=[]
        for path in batch:
            try: raw.append(inspect(path,games))
            except OSError: raw.append('read error')
        good=[i for i,v in enumerate(raw) if isinstance(v,tuple)]
        if good:
            proc=subprocess.run([audit,*[batch[i] for i in good]],capture_output=True,text=True)
            results=list(csv.DictReader(io.StringIO(proc.stdout)))
            if proc.returncode not in (0,1) or len(results)!=len(good):
                raise ValueError('Incomplete audit batch')
            result=dict(zip(good,results))
            lines=io.StringIO()
            writer=csv.writer(lines)
            writer.writerow(FIELDS)
            for i in good: writer.writerow(raw[i][0])
            lines.seek(0)
            selected=review(lines)
            if refs: selected=crosscheck(selected,refs)
            lookup={(v[0],v[1],v[2],v[5]=='.4MB'):v for v in selected}
            if linked:
                with tempfile.TemporaryDirectory() as d:
                    report=Path(d)/'batch.csv'
                    report.write_text(lines.getvalue())
                    linked(db,report)
        for i,v in enumerate(raw):
            num=start+i+1
            if not isinstance(v,tuple):
                yield dict(input=num,route=v or 'non-retail or invalid header')
                continue
            row,notes,saved,route=v
            code,rev,unit,crc,cart,marker=row
            a=result[i]
            if a['records']=='input-error':
                yield dict(input=num,code=code,route='read error')
                continue
            if (code,str(rev),crc)!=(a['code'],a['revision'],a['header_crc']):
                raise ValueError(f'Input changed during scan at row {num}')
            sel=lookup[code,str(rev),crc,bool(marker)]
            if refs and sel[-1] not in ('consistent','unlisted'):
                notes.append(sel[-1])
            if saved is not None:
                if sel[3]==4 and saved!=524288: notes.append('banked size mismatch')
                elif not saved: notes.append('empty save')
                elif sel[3]!=4 and saved>=524288: notes.append('review large save')
            if unit in (2,3) and any(a[k] in ('blank','missing','repeated-4K') for k in ('arm9i_data','arm7i_data')):
                route+=' / incomplete DSi'
            if a['startup']=='observed-stall': notes.append('startup warning')
            if a['records']=='invalid-relocation': notes.append('invalid ARM7i records')
            if a['records']=='segment-bounds': notes.append('invalid DSi ranges')
            yield dict(input=num,code=code,revision=rev,header_crc=crc,unit=unit,route=route,
                       arm9i=a['arm9i_data'],arm7i=a['arm7i_data'],layout=a['layout'],
                       selector=sel[3],source=sel[5],save_bytes=saved,review=' / '.join(notes),
                       reference_bytes='|'.join(sel[7:10]) if refs else '',linked='pass' if linked else 'not run')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--audit',type=Path,required=True)
    p.add_argument('--database',type=Path)
    p.add_argument('--references',type=Path)
    p.add_argument('--linked',action='store_true',help='require built launchers, Unicorn and arm-none-eabi-nm')
    args=p.parse_args()
    if not args.folder.is_dir(): p.error('Expected a directory')
    paths=sorted(f for f in args.folder.rglob('*') if f.suffix.lower()=='.nds' and f.is_file())
    if not paths: p.error('No .nds files found')
    db=args.database.read_bytes() if args.database else b''
    if args.database: parse_db(db)
    linked=None
    if args.linked:
        if not __debug__: p.error('Linked verification requires assertions')
        verify=runpy.run_path(str(ROOT/'tests/library-selector.py'))['verify']
        images=[(ROOT/n).read_bytes() for n in ('xmenu.dat','xulumenu.dsi')]
        def linked(data,report):
            # Bank-only test rows represent an empty title database.
            dummy=struct.pack('<4I',0xfeefab01,0x480000,0xfeefab02,0x500000)
            for image in images: verify(image,ROOT/'arm9/xulumenu-twl.elf',data or dummy,report)
    rows=list(scan(paths,args.audit.resolve(),db,args.references,linked))
    fields='input code revision unit header_crc route arm9i arm7i layout selector source save_bytes review reference_bytes linked'.split()
    with args.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fields)
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(Counter(row['route'] for row in rows),indent=2))
    if any(row['route']=='read error' for row in rows): raise SystemExit(1)


if __name__=='__main__': main()

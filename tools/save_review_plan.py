"""Group library evidence by game ID. Never change an installed selector."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path
from savetype_audit import parse_db, preview, audit
from savetype_crosscheck import FILES, MELON, SELECTOR, read_reference, sizes, parse_list


def plan(rows, database, references):
    games=parse_db(database)
    rom,wood,ace=(read_reference(references,n) for n in FILES)
    source=parse_list(rom.decode())
    others=sizes(wood,True),sizes(ace,False)
    defaults={r[0]:r for r in audit(games,source)}
    groups=defaultdict(list)
    for item in rows:
        if item['code']:
            if item['code'] not in defaults or item['code'] not in source:
                continue
            groups[item['code']].append(item)
    for code,group in sorted(groups.items()):
        r=defaults[code]
        target,current=r[2],r[3]
        value=MELON.get(source[code])
        evidence=[d[code] for d in others if d.get(code)]
        if not evidence or value not in SELECTOR or any(x!={value} for x in evidence):
            continue
        mismatches=[x for x in group if 'review selector' in x['review'].split(' / ')]
        if not mismatches:
            continue
        if any(i['source']=='.4MB' or 'marker' in i['review'] for i in group):
            action='hold marker'
        elif target==current:
            action='resolved by current selector'
        elif any(int(i['selector'])!=current for i in group):
            action='hold scan mismatch'
        elif games.get(code):
            action='hold existing cart record'
        elif target==4:
            action='bank and layout review'
        elif any(i['save_bytes'] and int(i['save_bytes'])!=value for i in group):
            action='hold existing save size'
        elif any(i['unit']=='3' or not i['route'].startswith('DS ranges OK') for i in group):
            action='hold unsupported route'
        elif r[-1]=='candidate' and target in (1,3):
            action='optional preview'
        else:
            action='hold built-in'
        yield (code,len(mismatches),current,target,value,len(evidence)+1,action),r


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scan',type=Path)
    p.add_argument('database',type=Path)
    p.add_argument('references',type=Path)
    p.add_argument('report',type=Path)
    p.add_argument('--approve',action='append',default=[],metavar='ID')
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if bool(a.approve)!=bool(a.output) or (a.output and a.output.suffix.lower()!='.preview'):
        p.error('Use --approve ID with --output NEW.preview')
    data=a.database.read_bytes()
    with a.scan.open(newline='') as stream:
        pairs=list(plan(csv.DictReader(stream),data,a.references))
    if a.approve:
        allowed=[r for info,r in pairs if info[-1]=='optional preview']
        result=preview(data,allowed,set(a.approve))
        with a.output.open('xb') as f: f.write(result)
        if a.output.read_bytes()!=result: raise ValueError('Preview did not verify')
    with a.report.open('x',newline='') as f:
        w=csv.writer(f)
        w.writerow(['code','files','selector','reference_selector','reference_bytes','sources','action'])
        w.writerows(info for info,_ in pairs)


if __name__=='__main__': main()

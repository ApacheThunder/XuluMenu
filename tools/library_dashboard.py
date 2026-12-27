"""Render a local comparison of two scans made with and without a cart database."""
import csv
import json
import sys
from pathlib import Path

def read(path):
    with path.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))

def build(defaults,cart):
    if len(defaults)!=len(cart) or not cart:
        raise ValueError('Expected two scans of the same files')
    output=[]
    for a,b in zip(defaults,cart):
        if any(a[k]!=b[k] for k in ('input','code','revision','header_crc','unit','route','arm9i','arm7i')):
            raise ValueError('Scan order or inputs changed')
        row=[b[k] for k in ('input','code','revision','header_crc','route','arm9i','arm7i','selector','source','review','reference_bytes')]
        output.append(row+[a['selector'],a['linked']])
    return output

HTML="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>N-Card | Library review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f8;color:#182c44;font:15px/1.48 system-ui,sans-serif}
header{background:#102a44;color:white;border-top:6px solid #2ac1ab}section,main{max-width:1320px;margin:auto;padding:26px 4%}
h1{font-size:32px;letter-spacing:-1px;margin:8px 0}header p{color:#c5d8e6;max-width:850px;margin:4px 0}b.brand{color:#6de6d0;font-size:13px;letter-spacing:2px}
nav,.filters{display:flex;gap:10px;flex-wrap:wrap}button,input,select{border:1px solid #becddd;background:white;padding:10px 14px;border-radius:8px;color:inherit;font:inherit}
button{cursor:pointer;text-align:left;flex:1;min-width:130px}button strong{display:block;font-size:24px}button[aria-pressed=true]{background:#11665f;color:white;border-color:#11665f}
input{flex:1;min-width:190px}.filters{align-items:center;margin:20px 0 10px}#count{font-weight:650;color:#35556d}
article{border:1px solid #d6dee7;overflow:auto;background:white;border-radius:9px;max-height:60vh}table{border-collapse:collapse;width:100%;min-width:1000px}th,td{text-align:left;padding:12px;border-bottom:1px solid #e4e9ef;vertical-align:top}
th{background:#e6eef6;position:sticky;top:0;font-size:13px;white-space:nowrap}td{font-size:14px}small{display:block;color:#52677a;font-size:12px}td:first-child{font:600 15px monospace}tr:hover{background:#f2fbfa}.alert{color:#994207;font-weight:600}
footer{font-size:13px;color:#456075;margin-top:12px}#page{display:flex;align-items:center;justify-content:flex-end;gap:10px;margin:12px 0}#page button{flex:none;min-width:0;padding:5px 13px}button:disabled{opacity:.45}
</style>
<header><section><b class="brand">N-CARD / OFFLINE LAB</b><h1>Library review</h1><p>Compare the built-in save settings with the archived cart database. Select a group to filter the table. All data stays in this file.</p></section></header>
<main><nav aria-label="Review groups"></nav><div class="filters"><input id="search" placeholder="Search game ID, CRC, route or finding" aria-label="Search"><select id="filter" aria-label="Other filters"><option value="">Any finding</option><option>review selector</option><option>references differ</option><option>review large save</option><option>startup warning</option><option>invalid ARM7i records</option><option>large map review</option><option>NAND save</option></select><span id="count" aria-live="polite"></span></div>
<article><table><thead><tr><th>Game ID</th><th>DS checks</th><th>ARM9i / ARM7i</th><th>Built-in scan</th><th>With archive</th><th>Findings</th><th>Reference bytes</th></tr></thead><tbody></tbody></table></article>
<div id="page"><button id="prev">Previous</button><span id="number"></span><button id="next">Next</button></div>
<footer>Reference order is melonDS, Wood and Acekard. A dash means unavailable. Input numbers refer to the sorted scan order. The linked check ran the compiled selectors against the built-in scan. It does not establish gameplay or save persistence. Check existing saves and overrides before changing a setting.</footer></main>
<script>
const rows=DATA_ROWS, $=s=>document.querySelector(s), size=60;
const labels=['None','512 B EEPROM','8 / 64 KiB EEPROM','256 KiB Flash','512 KiB banked'];
const groups={'All files':r=>true,'Cart conflicts':r=>r[9].includes('database conflict')||(r[8]=='cart'&&r[9].includes('review selector')),'Changed selector':r=>r[7]!=r[11],'Incomplete DSi':r=>r[4].includes('incomplete DSi'),'Default to review':r=>r[8]=='default'&&r[9].includes('review selector'),'Skipped':r=>!r[1]};
let current='Cart conflicts',page=0;
for(const [label,fn] of Object.entries(groups)){
 let b=document.createElement('button'),v=document.createElement('strong');v.textContent=rows.filter(fn).length;b.append(v,label);b.dataset.group=label;
 b.onclick=()=>{current=label;$('#search').value=$('#filter').value='';page=0;render()};$('nav').append(b)
}
function render(){
 document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.group==current));
 let q=$('#search').value.trim().toLowerCase(), f=$('#filter').value;
 const filtered=rows.filter(r=>groups[current](r)&&r.join(' ').toLowerCase().includes(q)&&(r[4]+' '+r[9]).includes(f));
 $('tbody').replaceChildren();$('article').scrollTop=0;
 for(const r of filtered.slice(page*size,(page+1)*size)){
  let tr=document.createElement('tr');
  function cell(s,detail,alert=false){let td=document.createElement('td');td.textContent=s||'–';if(alert)td.className='alert';if(detail){let t=document.createElement('small');t.textContent=detail;td.append(t)}tr.append(td)}
  cell(r[1],r[1]?'Rev '+r[2]+' · '+r[3]:'Input '+r[0]);cell(r[4],r[1]?'Input '+r[0]:'');cell(r[5],r[6]);cell(labels[r[11]],r[12]=='pass'?'Linked check passed':'');cell(labels[r[7]],r[8],r[7]!=r[11]);cell(r[9],null,!!r[9]);cell(r[10].split('|').map(v=>v||'–').join(' / '));$('tbody').append(tr)
 }
 $('#count').textContent=filtered.length+' files';$('#number').textContent=(filtered.length?page+1:0)+' / '+Math.ceil(filtered.length/size);$('#prev').disabled=!page;$('#next').disabled=(page+1)*size>=filtered.length;
}
$('#search').oninput=$('#filter').onchange=()=>{page=0;render()};$('#prev').onclick=()=>{page--;render()};$('#next').onclick=()=>{page++;render()};render();
</script></html>"""
if __name__=='__main__':
    base,archive,out=map(Path,sys.argv[1:])
    rows=build(read(base),read(archive))
    with out.open('x',encoding='utf-8') as f:
        f.write(HTML.replace('DATA_ROWS',json.dumps(rows,separators=(',',':')).replace('<',r'\u003c')))

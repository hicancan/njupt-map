"""Locally reduce published building room use to anonymous class-change bands; never package the source rows."""
from pathlib import Path
import argparse, datetime as dt, json, hashlib
ROOT=Path(__file__).resolve().parents[2]
TERM='2026-2027-1'
BUILDING='教1'
def minutes(v):h,m=v.split(':');return int(h)*60+int(m)
def band(n):return '0' if not n else '1' if n<=3 else '2' if n<=8 else '3'
def profile(pub):
    load=lambda f:json.loads(f.read_bytes())
    idx=load(pub/'rooms/index.json')
    assert idx['term']==TERM
    rooms={r['id'] for r in idx['rooms'] if r['campus']=='仙林' and r['building']==BUILDING};assert rooms
    periods=sorted(idx['periods'],key=lambda t:t['period']);assert [p['period'] for p in periods]==list(range(1,13))
    days=[]; codebook=[];first=None;hashes=hashlib.sha256();report={'class_occurrences':0,'rooms':len(rooms),'nonempty_days':0};paths=sorted((pub/'rooms'/TERM).glob('????-??-??.json')); assert len(paths)>7
    for f in paths:
        d=load(f);date=dt.date.fromisoformat(d['date']);assert f.stem==d['date']
        first=first or date;assert (date-first).days==len(days),'not a complete contiguous calendar'
        seen={};slots=[set() for _ in range(24)]
        for rm in rooms:
            for item in d['occupied'].get(rm,[]):
                if item['kind']!='class':continue
                a,b=item['periods'];key=(item['id'],a,b);assert 1<=a<=b<=12
                seen[key]=1;slots[(a-1)*2].add(key);slots[(b-1)*2+1].add(key)
        report['class_occurrences']+=len(seen);report['nonempty_days']+=bool(seen)
        bands=''.join(band(len(h)) for h in slots)
        if bands not in codebook:codebook.append(bands)
        days.append(codebook.index(bands));hashes.update(f.name.encode()+hashlib.sha256(f.read_bytes()).digest())
    r={'zone':'Asia/Shanghai','building':'仙林/'+BUILDING,'first':first.isoformat(),'last':date.isoformat(),'periods':[[minutes(p['start']),minutes(p['end'])] for p in periods],'bands':codebook,'days':days}
    return r,report|{'first':str(first),'last':str(date),'aggregate_input_sha256':hashes.hexdigest(),'room_index_sha256':hashlib.sha256((pub/'rooms/index.json').read_bytes()).hexdigest()}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('public_data',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args()
 d,r=profile(a.public_data);target=ROOT/'world/mods/campus_life/class-windows.json';out=json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n'
 if a.check:assert target.read_text()==out
 else:target.write_text(out)
 print(json.dumps(r,ensure_ascii=False),'bytes',len(out.encode()))

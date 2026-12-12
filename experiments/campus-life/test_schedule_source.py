"""Check named public dates against actual room-day rows; no individual row or name is emitted."""
import argparse,datetime,json,subprocess,tempfile
from pathlib import Path
from activity_windows import ROOT,TERM
def test(source):
    mod=ROOT/'world/mods/campus_life';p=json.loads((mod/'class-windows.json').read_bytes());idx=json.loads((source/'rooms/index.json').read_bytes())
    allowed={r['id'] for r in idx['rooms'] if r['campus']=='仙林' and r['building']=='教1'}
    expected={}
    for ds in ['2026-08-31','2026-11-16','2026-12-11','2026-12-12','2027-01-17']:
        d=json.loads((source/'rooms'/TERM/(ds+'.json')).read_bytes());periods=p['periods']
        for minute in [0,467,468,480,489,525,534,592,685,710,790,840,1140,1275]:
            starts=set();ends=set()
            for room in allowed:
                for row in d['occupied'].get(room,[]):
                    if row['kind']!='class':continue
                    a,b=row['periods'];key=(row['id'],a,b)
                    if periods[a-1][0]-12<=minute<periods[a-1][0]+2:starts.add((a,key))
                    if periods[b-1][1]<=minute<periods[b-1][1]+12:ends.add((b,key))
            # The model uses the largest change at a single start/end, not the sum of both directions.
            c=max([0]+[sum(1 for period,_ in values if period==i) for values in [starts,ends] for i in range(1,13)])
            at=datetime.datetime.fromisoformat(ds).replace(tzinfo=datetime.timezone(datetime.timedelta(hours=8)))+datetime.timedelta(minutes=minute)
            expected[int(at.timestamp())]=0 if not c else 1 if c<=3 else 2 if c<=8 else 3
    def lua(x):
        if isinstance(x,list):return '{'+','.join(map(lua,x))+'}'
        if isinstance(x,dict):return '{'+','.join('['+lua(k)+']='+lua(v) for k,v in x.items())+'}'
        return json.dumps(x,ensure_ascii=False)
    assert len(set(expected.values()))>2
    with tempfile.NamedTemporaryFile('w',suffix='.lua') as f:
        f.write('local level=dofile(arg[1])('+lua(p)+'); for at,val in pairs('+lua(expected)+') do assert(level("仙林/教1",at)==val); assert(level("仙林/行政楼",at)==0) end');f.flush()
        subprocess.run(['texlua',f.name,str(mod/'timing.lua')],check=True)
    print('Verified',len(expected),'building/date/time combinations and same-date gate isolation against public room data; no personal fields emitted.')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('public_data',type=Path);test(ap.parse_args().public_data)

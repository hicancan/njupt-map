"""Smoke the actual WebGL runtime: single ranges, manifest-to-detail replacement, a lit night, and picking."""
import argparse, hashlib, json
from pathlib import Path
from playwright.sync_api import sync_playwright

p=argparse.ArgumentParser();p.add_argument('--chrome',required=True);p.add_argument('--url',required=True);p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
m=json.loads((args.data/'manifest.json').read_text());room_indices=sorted(sorted(range(len(m['rooms'])),key=lambda i:hashlib.sha256(m['rooms'][i].encode()).digest())[:len(m['rooms'])//2])
camera=json.loads((Path(__file__).parents[1]/'benchmarks/round2/teaching.json').read_text());camera.update(width=700,height=394)
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=args.chrome,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-angle=swiftshader','--disable-dev-shm-usage'])
    for night,hhmm in [(False,'12:00'),(True,'20:00')]:
        page=b.new_page(viewport={'width':700,'height':394});errors=[];responses=[]
        page.on('pageerror',lambda x:errors.append(str(x)))
        page.on('response',lambda r:responses.append(r.status) if r.url.endswith('twin.pack') else None)
        page.route('**/__testpose.json',lambda r:r.fulfill(content_type='application/json',body=json.dumps(camera)))
        url=args.url.rstrip('/')+'/?time=2026-09-21T'+hhmm+':00%2B08:00&camera=__testpose.json'
        if night:url+='&rooms='+','.join(map(str,room_indices))
        page.goto(url)
        page.wait_for_function("window.twin?.progress.errors.length || (window.twin?.progress.detailBuildings?.length===8 && window.twin.progress.foliageInstances>=589)",timeout=150000)
        page.wait_for_timeout(900)
        progress=page.evaluate('window.twin.progress')
        assert not errors and not progress['errors'],(errors,progress)
        assert len(set(progress['detailBuildings']))==8 and progress['hiddenCoarseBatches']==16
        assert not set(responses)-{206} and len(responses)>=16
        assert (progress['emittingGlassInstances']>0)==night
        # The foreground teaching facade occupies this location on the committed camera.
        page.mouse.click(370,245)
        page.wait_for_function("typeof window.twin.lastPick==='string'",timeout=15000)
        pick=page.evaluate('window.twin.lastPick');assert pick in m['buildings']
        name='night' if night else 'noon';page.screenshot(path=str(args.out/(name+'.png')))
        receipt={'range_status':sorted(set(responses)),'requests':len(responses),'picked':pick,'detail_buildings':progress['detailBuildings'],'retired_batches':progress['hiddenCoarseBatches'],'tree_crowns':progress['foliageInstances'],'emitting_glass':progress['emittingGlassInstances'],'adapter':progress['adapter'],'errors':errors}
        (args.out/(name+'.json')).write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(name,json.dumps(receipt,ensure_ascii=False),flush=True);page.close()
    b.close()

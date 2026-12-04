"""Replay own 4 m synthetic witnesses, or a real unchanged Wayfind path, on native twinview.
Keep full per-tick traces. No visual mutation may alter any native foot/phase/support bit.
Usage: python replay_variants.py synthetic DRIVER OUT
       python replay_variants.py real DRIVER OUT PACK SAME_SOURCE_WORLD FULL_ROUTE SHORT_ROUTE
The output directory must not already exist. A false assertion returns nonzero after JSON.
"""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from physical_variants import ident,mutate,synth

def replay(driver,pack,site,test,out,trail=None):
 env={**os.environ,'AXIS_FRAME_TRACE':str(out.with_suffix('.trace').resolve())}
 p=subprocess.run([str(driver.resolve()),str(pack.resolve()),str(site.resolve()),*test],env=env,capture_output=True,text=True)
 out.with_suffix('.stderr').write_text(p.stderr)
 if p.returncode:raise RuntimeError(f'{pack.name}, {out}: {p.stderr.strip()}')
 j=json.loads(p.stdout);out.with_suffix('.json').write_text(json.dumps(j,ensure_ascii=False,indent=1))
 b=out.with_suffix('.trace').read_bytes(); same=b==trail if trail is not None else None
 return {'phase':j['phase']['phase'] if isinstance(j['phase'],dict) else j['phase'],'frames':j.get('frames',0),'max_frame_dz_m':j.get('max_frame_dz_m'),'terminal_xy_error_m':j.get('terminal_xy_error_m'),'trace_bytes':len(b),'trace_sha256':ident(b),'byte_identical':same},b

def scan(driver,out,pack=None,site=None,full=None,short=None):
 out.mkdir(parents=True,exist_ok=False); reports={};checks=[]; sets=[];synthetic=pack is None
 if synthetic:
  src=out/'input';synth(src);site=src/'site'
  for tag,expect in [('continuous','arrived'),('tread145','arrived'),('cliff350','blocked'),('void650','blocked')]:
   sets.append((tag,src/tag,[(direction,['--line',json.dumps(line)],expect) for direction,line in [('east',[[-2,0],[2,0]]),('west',[[2,0],[-2,0]])]],(0,0,0)))
 else:sets=[('campus',pack,[('full',[str(full.resolve())],'arrived'),('prefix',[str(short.resolve())],'arrived')],(58.96714650068758,-827.0988242483203,-17.177))]
 for tag,source,tests,at in sets:
  sub=out/tag;sub.mkdir();reports[tag]={};records=reports[tag];traces={}
  for mode in ['original','strip','repaint','joints']:
   path=source if mode=='original' else sub/mode
   diff=mutate(source,path,mode,at) if mode!='original' else None
   records[mode]={'mutation':diff,'walks':{}}
   for label,args,expect in tests:
    res,trace=replay(driver,path,site,args,sub/(mode+'-'+label),traces.get(label))
    if mode=='original':traces[label]=trace
    records[mode]['walks'][label]=res
    checks.append(bool(trace) and res['phase']==expect and (mode=='original' or res['byte_identical']))
 result={'passed':all(checks),'checks':len(checks),'type':'independent synthetic mechanism analogues' if synthetic else 'same-source campus route, original draw and three decisive render mutations','binary_sha256':ident(driver.read_bytes()),'cases':reports}
 (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({'passed':result['passed'],'checks':len(checks),'output':str(out/'summary.json')}));return result['passed']
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='kind',required=True)
 for k in ['synthetic','real']:
  a=s.add_parser(k)
  for arg in (('driver','out') if k=='synthetic' else ('driver','out','pack','site','full','short')):a.add_argument(arg,type=Path)
 a=p.parse_args();kw=vars(a);del kw['kind'];sys.exit(not scan(**kw))

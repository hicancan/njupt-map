"""Native positive and negative controls on the same physical package and exact local public site.
These positions were frozen when the source stairs and side faces were registered; do not
interpret arriving at the library exterior target as passing these independent obstacles.
"""
import argparse,json,sys
from pathlib import Path
from replay_variants import replay
def controls(driver,pack,world,out):
 out.mkdir(parents=True,exist_ok=False);cases={};results={}
 for i,y in enumerate((-199.471397,-193.471397,-187.471397)):
  for name,a,b in [('up',49.959,66.859),('down',66.859,49.959)]:
   cases[f'{name}-{i}']=( [[a,y],[b,y]],'arrived')
 for i,(y0,y1) in enumerate(((-209.55,-205.50),(-177.45,-181.50))):
  for name,a,b in [('in',y0,y1),('out',y1,y0)]:
   cases[f'side-{name}-{i}']=([[61.5,a],[61.5,b]],'blocked')
 cases['real-outer-wall']=([[65.85,-193.471397],[71.5,-193.471397]],'blocked')
 cases['south-pool-interior']=([[57.6279237282,-811.9429801458],[58.,-811.9429]],'no_standable_start')
 for name,(line,expect) in cases.items():
  r,trace=replay(driver,pack,world,['--line',json.dumps(line)],out/name)
  j=json.loads((out/(name+'.json')).read_bytes());results[name]={'expected':expect,'phase':r['phase'],'frames':r['frames'],'foot_m':j.get('foot_m'),'max_frame_dz_m':j.get('max_frame_dz_m'),'start_relocation_m':j.get('start',{}).get('offsetM'),'ok':r['phase']==expect and (expect=='no_standable_start' or j['start']['offsetM']<.01)}
 output={'all_pass':all(v['ok'] for v in results.values()),'expected_positives':6,'expected_negatives':6,'cases':results};(out/'summary.json').write_text(json.dumps(output,indent=2));print(json.dumps({k:v['phase'] for k,v in results.items()}));return output['all_pass']
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for arg in ('driver','pack','world','out'):p.add_argument(arg,type=Path)
 a=p.parse_args();sys.exit(not controls(**vars(a)))

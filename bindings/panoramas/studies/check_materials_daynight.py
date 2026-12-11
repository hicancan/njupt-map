"""Verify image-only rotation consistency; this tool never generates a map camera."""
import json,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
def ray(face,uv):
 u,v=(np.asarray(uv)-399.5)/400.; q=np.array({'f':[u,1.,-v],'b':[-u,-1.,-v],'r':[1.,-u,-v],'l':[-1.,u,-v]}[face]);return q/np.linalg.norm(q)
def angle(a,b):return math.degrees(math.atan2(np.linalg.norm(np.cross(a,b)),a@b))
def measure(rows):
 def calc(k):
  a=np.array([ray(x['face'],x['source_px']) for x in rows]);b=np.array([ray(x['face'],x[k][0]) for x in rows])
  rot=Rotation.align_vectors(b[:3],a[:3])[0];dif=np.array([angle(x,y) for x,y in zip(rot.apply(a),b)])
  return {'held_median_deg':float(np.median(dif[3:])),'held_max_deg':float(max(dif[3:])),'errors_deg':dif.tolist(),'left_trunk_base_to_roof_frame_day_deg':angle(a[7],a[1]),'left_trunk_base_to_roof_frame_night_deg':angle(b[7],b[1]),'rear_annex_to_front_tower_day_deg':angle(a[6],a[0]),'rear_annex_to_front_tower_night_deg':angle(b[6],b[0])}
 return {k:calc(k) for k in ['refined_6','refined_10','refined_15']}
if __name__=='__main__':
 d=json.loads(Path(__file__).with_name('historic-materials-daynight.json').read_text());m=measure(d['correspondences'])
 for k,v in m.items():
  for n,x in v.items():np.testing.assert_allclose(x,d['measured'][k][n],rtol=0,atol=1e-5)
 print('Three window scales reproduced. Approximate relative orientation only; the absolute poses remain unresolved.')

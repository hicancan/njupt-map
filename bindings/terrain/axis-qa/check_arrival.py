"""Report the exterior entrance/02 wall-side stance independently of the follow event."""
import argparse,json
from pathlib import Path
import numpy as np
from pyproj import Transformer
from shapely.geometry import shape,LineString,Point
from shapely.ops import transform,nearest_points
def go(root,stage,pack,walk):
 m=json.loads((pack/'manifest.json').read_bytes()); j=json.loads(walk.read_bytes());ox,oy=m['origin_easting_northing']; tr=Transformer.from_crs(4326,32650,always_xy=True).transform
 def xy(x,y):
  a,b=tr(x,y); return np.asarray(a)-ox,np.asarray(b)-oy
 models=json.loads((stage/'model.json').read_bytes()); shell=transform(xy,shape(next(v['geometry'] for v in models['buildings'] if v['id']=='仙林/图书馆')))
 target=Point(j['requested_target_xy_m']);entrances={v['properties']['id']:transform(xy,shape(v['geometry'])).distance(target) for v in json.loads((root/'map/layers/entrances.geojson').read_bytes())['features'] if v['properties']['parent']=='仙林/图书馆'}
 def contact(pt):
  p=Point(pt[:2]);on_shell=nearest_points(shell.boundary,p)[0];on_shell_target=nearest_points(shell.boundary,target)[0];d=p.distance(target)
  return {'centre_to_target_m':d,'frozen_other_diagnostic_centre_below_0_20m_pass':d<.2,'centre_to_shell_m':shell.boundary.distance(p),'inside_building':shell.contains(p),'tangential_wall_projection_delta_m':on_shell_target.distance(on_shell),'segment_length_inside_building_m':LineString([p,target]).intersection(shell).length,'body_edge_to_shell_m':shell.boundary.distance(p)-.24}
 after=j.get('stationary_after_arrival');return {'registered_entrances_to_target_m':entrances,'nearest_target':min(entrances,key=entrances.get),'source_target_to_actual_shell_m':shell.boundary.distance(target),'at_arrival_event':contact(j['foot_m']),'after_native_braking_2s':contact(after['final_foot_m']) if after else None,'phase':j['phase'],'continues_into_building':False,'scope':'Registration and reachable outdoor contact only; neither door opening nor a subsequent indoor route is established.'}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 for k in ('root','stage','pack','walk'):p.add_argument(k,type=Path)
 a=p.parse_args();print(json.dumps(go(a.root,a.stage,a.pack,a.walk),ensure_ascii=False,indent=2))

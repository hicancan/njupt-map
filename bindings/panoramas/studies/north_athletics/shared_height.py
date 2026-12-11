"""Replay northern sports multi-view observability. No ground station is fitted here.
Run via .venv-locked; optional --output file. Pure stdout otherwise."""
import sys, json, argparse, hashlib
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=D.parents[1]/'njupt-map');p.add_argument('--gym',type=Path,default=D/'gym-results.json');p.add_argument('--output',type=Path);o=p.parse_args()
sys.path.insert(0,str(o.repo));from src.bindings.panorama_visual import cube_ray,basis
from src.bindings.panorama_air import CampusTerrain
tr=CampusTerrain(o.repo);f=o.repo/'bindings/panoramas/aerial.json';A=json.loads(f.read_bytes())['scenes']['xl_air_suseq'];O=np.r_[A['xy_m'],A['z_m']];GY=json.loads(o.gym.read_bytes()); X=np.array(GY['xy_candidate_m'])
yaw=lambda r:np.degrees(np.arctan2(r[0],r[1]))%360
def sweep(name,xy0):
    u,v=xy0;r=basis([0,0,0,A['heading_deg'],0,0])@cube_ray({'face':'r','pixel':[u,v]},2560)
    out=[]
    for h in [0,6,12]:
        xy=O[:2]
        for _ in range(15):xy=O[:2]+r[:2]*(tr(*xy)+h-O[2])/r[2]
        out.append({'height_hypothesis_above_terrain_m':h,'ray_intersection_xy_m':np.round(xy,2).tolist(),'bearing_from_gym_deg':round(yaw(xy-X),3)})
    q=out[-1]['bearing_from_gym_deg']-out[0]['bearing_from_gym_deg']
    return dict(candidate=name,source_face_r_pixel=xy0,assumption_sweep=out,total_abs_bearing_change_over_12m_deg=round(abs(q),3))
obj={'format':'north-athletics-observability/1','status':'diagnostic-only; no pose write','private_source':'85768499bc303656574d180da65413a133bb1f40','aerial_pose_source_file_sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'aerial_source':{'id':'xl_air_suseq','width':2560,'face':'r','atlas_rows_512px':[3,4,5],'source_tiles':'panos/sushenan.tiles/r/l3/{row}/l3_r_{row}_{col}.jpg','detail_roi_in_full_face':[310,1472,1730,1874],'purpose':'One new original aerial, not six independent observations. Image belongs only in private observation cache.'},'visual_identifications':[{'object':'near football grandstand, narrow east/basketball side','aerial':'right-face full-source ROI [850,1545,1025,1655]; distinguish opposite larger shaded grandstand at [450,1505,700,1610]','gym':'R, full-cube 900-preview x≈0..285 y≈390..451 (base screened by hedge)','basketball':'B, reduced-face y starts at source row 1024, x≈460..775 y≈120..180 (basketball fence and baskets in front)','assessment':'Physical object seen in all three. End returns and roof tip not interchangeable with the foot of a specific post; ground-level identity unavailable.'},{'object':'basketball paint, netted blue tennis bank','aerial':'interleaved paint layout and facility boundaries visible','basketball':'near and far centre rings visible','gym':'screened by trees/housing; no individually matched centre mark','assessment':'2-view object group only; locally assumed ring radius cannot determine camera height of the gym.'},{'object':'old gym, dorm 49 and other dorms','aerial':'footprint and roofs distinguishable, individual points of front approach partly on far side of building','gym':'end-wall 49 identifiable; ground behind noticeboard, parked cars, trees; main door stair and planting plinth are raised surfaces','basketball':'roof silhouettes beyond fences/trees, no independently identified corresponding grade vertex','assessment':'No robust 3-view surveyed ground control.'}],'gym_held_horizontal_rms_deg':GY['held_object_error_deg']['rms'],'near_stand_endpoint_condition':sweep('remote canopy end, station bracket only',[1008,1550]),'reference_opposite_side_condition':sweep('distal end of opposite wider stand as identity control, not used for resection',[640,1525]),'numerics_meaning':'H above sampled terrain is varied 0/6/12m, re-intersecting the same measured original aerial pixel. Bearings are predictions at the prior ground horizontal fit. This is observability along an aerial ray, not precision of surveyed roof height or posterior interval. Unknown capture dates, vegetation, and cropped facade do not permit identifying a common ground foot. Defensible height grade-ties fit/holdout: 0/0.','runtime_poses_added':0,'independently_checked_eye_height_m':None}
s=json.dumps(obj,ensure_ascii=False,indent=2)+'\n';print(s,end='') if not o.output else o.output.write_text(s)

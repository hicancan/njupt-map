"""Independent, fail-closed camera challenge for the south-gate plaza."""
import argparse
import json
from pathlib import Path
import runpy
import numpy as np

from .panorama_air import CampusTerrain
from .panorama_ground import ROOT, rounded, stats, wrap
from .panorama_visual import basis, cube_ray, plumb_basis


def intersection(lines):
    abc = np.array([np.cross([*a,1],[*b,1]) for a,b in lines],float)
    abc /= np.linalg.norm(abc[:,:2],axis=1,keepdims=True)
    return np.linalg.lstsq(abc[:,:2],-abc[:,2],rcond=None)[0]


def audit(root):
    p=Path(root)/'bindings/panoramas'
    c=json.loads((p/'studies/gate-plaza-controls.json').read_bytes())
    gate=json.loads((p/'visual/xl_gro_nmgc.json').read_bytes())
    georeg=runpy.run_path(str(p/'register_gate_road.py'))['registration']
    reg=georeg(root,json.loads((p/'gate-road-controls.json').read_bytes()))
    A=np.array(reg['affine_uv1_to_xz'])
    bl=c['ball_points']
    xy=np.array([[*((np.array(o['nadir_uv_px'])+.5)*1000/2560-.5),1]@A for o in bl])
    # Physically vertical supports determine tilt; a road can slope, so do NOT
    # use the pavement's vanishing point as a measurement of the horizon.
    pr,plumb_check=plumb_basis(c['plumbs_1792'],1792)
    raw_vanish=intersection(c['paving_lines_896']); roof=intersection(c['roof_lines_896'])
    raw_axis=cube_ray({'face':'f','pixel':raw_vanish},896)
    shafts={o['part']:np.array(o['world_xy_m']) for o in gate['controls'] if 'part' in o}
    zaxis=np.mean([shafts[b]-shafts[a] for a,b in c['axis_part_pairs']],axis=0)
    ray=basis([0,0,0,0,*pr])@raw_axis
    yaw=np.degrees(np.arctan2(*zaxis))-np.degrees(np.arctan2(*ray[:2]))
    B=basis([0,0,0,yaw,*pr])
    def ray_world(face,point,width):
        return B@cube_ray({'face':face,'pixel':point},width)
    rays=np.array([ray_world('b',o['back_uv_1000'],1000) for o in bl])
    normals=np.column_stack((-rays[:,1],rays[:,0]))
    normals /= np.linalg.norm(normals,axis=1,keepdims=True)
    camera=np.linalg.lstsq(normals,np.sum(normals*xy,axis=1),rcond=None)[0]
    terrain=CampusTerrain(root)
    def eye_est(x,r):
        return terrain(*x)-r[2]*np.linalg.norm(x-camera)/np.linalg.norm(r[:2])
    z=float(np.median([eye_est(x,r) for x,r in zip(xy,rays)]))
    def azcheck(o):
        v=ray_world(o['face'],o['pixel'],o['width'])
        off=o['world_xy_m']-camera
        return rounded(wrap(np.rad2deg(np.arctan2(*off))-np.rad2deg(np.arctan2(*v[:2]))))
    feet=[{'feature':o['feature_id'],'held_camera_z_m':rounded(
           eye_est(np.array(o['world_xy_m']),ray_world('f',o['pixel'],1792)))}
          for o in c['plinths_1792']]
    for o in feet:o['delta_z_m']=rounded(o['held_camera_z_m']-z)
    flags={o['feature_id']:azcheck(o) for o in c['flag_shaft_check']}
    return {'schema':'gate-ground-challenge/1','scope':'diagnostic only; do not use as signed release pose',
            'scene':c['scene'],'candidate_xy_m':rounded(camera),'candidate_z_m':rounded(z),
            'candidate_eye_m':rounded(z-terrain(*camera)),'heading_deg':rounded(yaw%360),
            'cube_rdf_to_enu':rounded(B),'paving_vs_roof_vanishing_px':rounded(np.linalg.norm(roof-raw_vanish)),
            'plumb_holdout_deg':plumb_check,'axis_elevation_deg':rounded(np.rad2deg(np.arcsin(ray[2]))),
            'flag_held_azimuth_deg':flags,'flag_holdout_rms_deg':stats(list(flags.values()))['rms'],
            'flag_group_count':1,'gate_holdout_azimuth_deg':{o['feature_id']:azcheck(o) for o in gate['controls']},
            'plinth_height_holdouts':feet,'status':'not_accepted' if max(abs(o['delta_z_m']) for o in feet)>.3
                                                          else 'needs_independent_review'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT);a=p.parse_args()
    path=a.root/'bindings/panoramas/studies/gate-plaza-result.json'
    path.write_text(json.dumps(audit(a.root),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(path.read_text(encoding='utf-8'))


if __name__=='__main__':
    main()

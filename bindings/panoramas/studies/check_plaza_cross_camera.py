"""Recompute held south plaza cross-camera/near-grade/vertical evidence. No private photo is required.
python check_plaza_cross_camera.py --map-root <checkout> --observations south-plaza-cross-camera.json --check
"""
import argparse, hashlib, json, math, runpy, sys
from pathlib import Path
import numpy as np
from scipy.stats import theilslopes


def cross(root, ties):
    sys.path.insert(0, str(root.resolve()))
    from src.bindings.panorama_visual import cube_ray
    R = root / 'bindings/panoramas'
    read = lambda name: json.loads((R / name).read_bytes())
    near = read('studies/gate-plaza-result.json')
    anchor = read('studies/nmwai-independent-result.json')
    cfg = read('visual/xl_gro_nmwai.json')
    flag = {x['feature_id']: np.array(x['world_xy_m']) for x in cfg['controls'] if x['feature_id'].endswith('mast')}
    a = np.array(anchor['xy_m'])
    p = np.array(near['candidate_xy_m'])
    az = anchor['z_m']
    A, P = [np.array(q['cube_rdf_to_enu']) for q in (anchor, near)]

    def ray(B, face, uv):
        r = B @ cube_ray({'face': face, 'pixel': uv}, ties['width'])
        return (r[:2] / np.linalg.norm(r[:2]), r[2] / np.linalg.norm(r[:2]))

    def check(name, uv, xy=None):
        fa, fp = ('f', 'b') if xy is not None else ('b', 'f')
        ra, sa = ray(A, fa, uv[0])
        rp, sp = ray(P, fp, uv[1])
        angle = math.degrees(math.acos(np.clip(abs(np.dot(ra, rp)), 0, 1)))
        if xy is None:
            da, dp = np.linalg.solve(np.stack([ra, -rp], axis=1), p - a)
            xy = a + da * ra
        else:
            da = np.linalg.norm(xy - a)
            dp = np.linalg.norm(xy - p)
        target_z = az + da * sa
        pred_z = target_z - dp * sp
        return dict(id=name, xy_m=xy.tolist(), d_anchor=float(da), d_plaza=float(dp), cross_deg=angle, za=target_z, plaza_z_m=pred_z, ok=bool(fa == 'f' or angle > 5))
    aa = [check(n, (u, v), flag[n]) for n, u, v in ties['pole_tips_nmwai_f_nmgc_b']]
    bb = [check(n, (u, v)) for n, u, v in ties['sign_corners_nmwai_b_nmgc_f']]
    center = lambda rows: float(np.median([r['plaza_z_m'] for r in rows if r['ok']]))
    ca, cb = (center(aa), center(bb))
    old_z = [r['held_camera_z_m'] for r in near['plinth_height_holdouts']]
    return dict(stations=[anchor['scene'], near['scene']], input_anchor_z=az, poles=aa, roof_sign=bb, south_median=ca, north_median=cb, group_difference_m=cb - ca, previous_ball_grade_z=near['candidate_z_m'], old_four_plinth_z=old_z, decision='Diagnostic only; original plinths kept withheld; matched poles represent one physical group; no absolute surveyed truth.')

def lateral(root, obs):
    root = root.resolve()
    sys.path.insert(0, str(root))
    p = root / 'bindings/panoramas'
    from src.bindings.panorama_visual import cube_ray
    from src.bindings.panorama_air import CampusTerrain
    old = json.loads((p / 'studies/gate-plaza-result.json').read_bytes())
    A = np.array(runpy.run_path(str(p / 'register_gate_road.py'))['registration'](root, json.loads((p / 'gate-road-controls.json').read_bytes()))['affine_uv1_to_xz'])
    inv = np.linalg.inv(A[:2])
    dem = CampusTerrain(root)
    c = np.array(old['candidate_xy_m'])
    basis = np.array(old['cube_rdf_to_enu'])
    data = []
    for name, group, face, uv, xy0 in obs['features']:
        xy = np.array(xy0)
        native = ((xy - A[2]) @ inv + 0.5) * 2.56 - 0.5
        vec = xy - c
        dist = np.linalg.norm(vec)
        rr = basis @ cube_ray({'face': face, 'pixel': uv}, 800)
        slope = rr[2] / np.linalg.norm(rr[:2])
        z = dem(*xy) - dist * slope
        az = np.degrees(np.arctan2(rr[0], rr[1]) - np.arctan2(vec[0], vec[1]))
        az = (az + 180) % 360 - 180
        data.append(dict(id=name, group=group, distance_m=float(dist), aerial_native_uv=native.tolist(), ground_native_uv=((np.array(uv) + 0.5) * 1792 / 800 - 0.5).tolist(), bearing_error_deg=float(az), world_z=float(z), dz_to_frozen_eye_m=float(z - old['candidate_z_m'])))
    grouped = {g: float(np.median([r['world_z'] for r in data if r['group'] == g])) for g in sorted(set((r['group'] for r in data)))}
    return dict(nearby_ties=data, median_by_group=grouped, median_z=float(np.median([r['world_z'] for r in data])), max_abs_dz_to_frozen_eye=float(max((abs(r['dz_to_frozen_eye_m']) for r in data))), old_eye_z=old['candidate_z_m'], frozen_nearby_z_vs_four_historical_pier_contacts=[row['delta_z_m'] for row in old['plinth_height_holdouts']], status='Diagnostic; do not discard original pier-foot holdouts or extrapolate a local DEM grade correction.')

def third(root, data, dual, lateral):
    root = root.resolve()
    sys.path.insert(0, str(root))
    from src.bindings.panorama_visual import cube_ray
    p = root / 'bindings/panoramas'
    rows = json.loads((p / 'ground-visual.json').read_bytes())
    rows = rows.get('scenes', rows.get('captures', rows))
    q = rows[data['scene']]
    cfg = json.loads((p / 'visual/xl_gro_qizi.json').read_bytes())
    pos = next((c['world_xy_m'] for c in cfg['controls'] if c['feature_id'] == data['feature']))
    ray = np.array(q['cube_rdf_to_enu']) @ cube_ray(dict(face=data['face'], pixel=data['native_pixel']), data['width'])
    d = float(np.linalg.norm(np.array(q['xy_m']) - pos))
    rise = d * ray[2] / np.linalg.norm(ray[:2])
    z = {name: float(a['z_estimate_m'] + rise) for name, a in q['eye_elevation_ties'].items()}
    st = next((x for x in dual['poles'] if x['id'] == data['feature']))
    dh = st['za'] - st['plaza_z_m']
    anchor = st['za']
    dp = st['d_plaza']
    plaza = lateral['median_z'] + dh
    pitch = np.degrees(np.arctan(dh / dp) - np.arctan((anchor - lateral['median_z']) / dp))
    return dict(feature=data['feature'], near_view=q['status'], near_range_m=d, near_z_for_every_datum_m=z, mid_range_m=st['d_anchor'], mid_z_m=anchor, far_range_m=dp, far_z_with_lateral_ties_m=plaza, far_minus_highest_near_m=plaza - max(z.values()), far_minus_anchor_m=plaza - anchor, south_elevation_angle_reduction_to_match_anchor_deg=float(pitch), decision='Relative inconsistency exists in south-facing rays alone. The numerical elevation-angle correction is a sensitivity only, not a fitted pitch. The first two stations share plan points; near view is held/diagnostic. Changes in historical flagpole installation, absolute anchors, registration, or cube pitch/stitching are not ruled out. Do not modify DEM, candidate geometry, or old holdouts.')

def gravity(root, obs, third):
    sys.path.insert(0, str(root.resolve()))
    from src.bindings.panorama_visual import cube_ray
    p = root / 'bindings/panoramas'
    old = json.loads((p / 'studies/gate-plaza-result.json').read_bytes())
    gravity = np.array(old['cube_rdf_to_enu'])[2]
    oldp = float(np.degrees(np.arcsin(gravity[2])))
    oldroll = float(np.degrees(np.arctan2(gravity[0], -gravity[1])))

    def pitch(face, y0, y1, m, c, roll):
        rays = [cube_ray({'face': face, 'pixel': [m * y + c, y]}, 1792) for y in (y0, y1)]
        n = np.cross(*rays)
        r = np.tan(np.deg2rad(roll))
        return float(np.rad2deg(np.arctan((n[1] - r * n[0]) / n[2] / np.sqrt(1 + r * r))))
    out = []
    for row in obs:
        d = np.array(row['points'])
        x, y = d.T
        yy = [float(y.min()), float(y.max())]
        m, c, l, h = theilslopes(x, y, method='joint')
        f = lambda mm, roll=oldroll: pitch(row['face'], *yy, mm, float(np.median(x - mm * y)), roll)
        out.append(dict(id=row['id'], n=len(x), pitch_deg=f(m), track_variation_deg=[f(l), f(h)], roll_sensitivity_deg=[f(m, oldroll - 0.5), f(m, oldroll + 0.5)], median_abs_edge_residual_px=float(np.median(np.abs(x - (m * y + c))))))
    allp = [a['pitch_deg'] for a in out]
    return dict(front_axis_pitch_old_deg=oldp, roll_old_deg=oldroll, south_finial_explanation_if_entirely_plaza_pitch_deg=oldp + third['south_elevation_angle_reduction_to_match_anchor_deg'], uprights=out, median_deg=float(np.median(allp)), range_deg=[min(allp), max(allp)], structural_edges_median_deg=float(np.median([s['pitch_deg'] for s in out if s['id'] in {'left_distant_tower_wall', 'left_near_facade_pilaster', 'right_near_cylindrical_support'}])), scope='Indicative side-face plumb directions, not a surveyed gravity measurement. Theil line-fit variation is within-image; neither actual structural lean nor stitch systematics lies within that interval. A rigid cylinder contour is not an exact axis at finite range; report it separately.')

def assert_same(x,y):
    if isinstance(y,dict):
        assert set(x)==set(y)
        for k in y: assert_same(x[k],y[k])
    elif isinstance(y,list):
        assert len(x)==len(y)
        for i,j in zip(x,y): assert_same(i,j)
    elif type(y) in (int,float): np.testing.assert_allclose(x,y,atol=0.002,rtol=0.)
    else: assert x==y

def main():
    a=argparse.ArgumentParser(description=__doc__); a.add_argument('--map-root',type=Path,required=True);a.add_argument('--observations',type=Path,required=True);a.add_argument('--check',action='store_true');opt=a.parse_args()
    j=json.loads(opt.observations.read_bytes())
    for n,expected in j['checksums_for_input_map_files'].items():
        if hashlib.sha256((opt.map_root/n).read_bytes()).hexdigest()!=expected: raise ValueError(f'bound map input changed: {n}')
    c=cross(opt.map_root,j['cross'])
    l=lateral(opt.map_root,j['lateral'])
    t=third(opt.map_root,j['third'],c,l)
    g=gravity(opt.map_root,j['edge_tracks'],t)
    out={'cross':c,'lateral':l,'third':t,'gravity':g}
    if opt.check: assert_same(out,j['results'])
    print(json.dumps({'status':j['decision'],'lateral_z_m':l['median_z'],'south_and_north_z_gap_m':c['group_difference_m'],'flag_delta_m':t['far_minus_anchor_m'],'new_uprights_pitch_deg':g['median_deg']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()

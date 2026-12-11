"""Rebuild approximate aerial poses from the tour catalogue and authored roof proxies.

No photograph, network access, or credential is needed. Output is a registration
hypothesis in the authored world frame, never a correction to the authored data.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np
from pyproj import Geod
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
from scipy.optimize import least_squares
from shapely.geometry import shape

from src.bindings.amap import wgs84 as gcj_to_wgs
from src.bindings.panorama_nadir import read_photo_controls, fit_photo_checked
from src.map.authored import ROOT, M_TO_WGS, WGS_TO_M, load_layers, origin_of, project_local


def wrap(v):
    return (v + 180.) % 360. - 180.


def grid_bearing_of_true_north(xy, origin):
    """Project a short geodesic pointing true north; negative east of the central meridian."""
    en=np.asarray(xy,dtype=float)+np.asarray(origin,dtype=float)
    lon,lat=M_TO_WGS(*en)
    north_lon,north_lat,_=Geod(ellps='WGS84').fwd(lon,lat,0.,20.)
    de,dn=np.array(WGS_TO_M(north_lon,north_lat))-en
    return math.degrees(math.atan2(de,dn))


def heading_from_north(north_deg, xy, origin):
    """The source's north is *ath at true north*, not true azimuth at ath=0."""
    if not math.isfinite(north_deg):
        raise ValueError('non-finite panorama north')
    return (grid_bearing_of_true_north(xy,origin)-north_deg)%360.


def check_source_index(index, required):
    """Accept a small provenance/compass index, never ingest or copy private Tour XML."""
    if (index.get('format')!='njupt-panorama-source-index/1' or
        index.get('source_id')!='njupt-panorama' or not re.fullmatch(r'[0-9a-f]{40}',index.get('revision','')) or
        not re.fullmatch(r'[0-9a-f]{64}',index.get('tour_xml_sha256',''))):
        raise ValueError('invalid panorama source provenance')
    north=index.get('north_deg',{})
    for key in required:
        if isinstance(north.get(key),bool) or not isinstance(north.get(key),(int,float)) or not math.isfinite(north[key]):
            raise ValueError(f'no finite true-north azimuth for {key}')
    return north


def bd_to_wgs(lng, lat):
    """Approximate BD-09 -> GCJ-02 -> WGS84; empirically compared, not a surveyed transformation."""
    x, y = lng - .0065, lat - .006
    k = math.pi * 3000 / 180
    r = math.hypot(x, y) - .00002 * math.sin(y * k)
    t = math.atan2(y, x) - .000003 * math.cos(x * k)
    return gcj_to_wgs(f'{r * math.cos(t)},{r * math.sin(t)}')


class CampusTerrain:
    """Metres up relative to the Luanti world datum. Same authored controls/interpolation as world.columns.terrain.

    Continuous pre-voxel reference surface (not water-bed or building foundation edits).
    """
    def __init__(self, root=ROOT):
        layers = load_layers(root, ('campuses', 'terrain'))
        self.origin = origin_of(layers)
        (self.datum,) = (f['properties']['height_m'] for f in layers['terrain']
                         if f['properties']['kind'] == 'datum')
        pts, heights = [], []
        for f in layers['terrain']:
            if f['properties']['kind'] in ('datum','grade','relief'):
                g = project_local(shape(f['geometry']), self.origin)
                pts.append((g.x, g.y))
                heights.append(f['properties']['height_m'] - self.datum)
        self._lin = LinearNDInterpolator(pts, heights)
        self._near = NearestNDInterpolator(pts, heights)

    def __call__(self, east, north):
        z = np.asarray(self._lin(east, north))
        if z.size == 1 and z.ndim == 0:
            return float(z) if np.isfinite(z) else float(self._near(east, north))
        return np.where(np.isfinite(z), z, self._near(east, north))


@dataclass(frozen=True)
class Control:
    label: str
    id: str
    xyz: tuple
    ath: float
    atv: float
    # Rough measure of centroid placement ambiguity, not a statistical uncertainty.
    depth_m: float


def geotag_xy(s, origin, mode):
    lon, lat = s['lng'], s['lat']
    if mode == 'BD-09':
        lon, lat = bd_to_wgs(lon, lat)
    elif mode == 'GCJ-02':
        lon, lat = gcj_to_wgs(f'{lon},{lat}')
    elif mode != 'WGS84':
        raise ValueError(f'unknown frame {mode}')
    return np.array(WGS_TO_M(lon,lat)) - origin


def project(pose, xyz):
    delta = np.asarray(xyz) - np.array(pose[:3])
    dist = np.hypot(delta[...,0], delta[...,1])
    return wrap(np.degrees(np.arctan2(delta[...,0], delta[...,1]))-pose[3]), np.degrees(
        np.arctan2(-delta[...,2], dist))


def sphere_error(a, v, b, w):
    """Great-circle angle in degrees, with stable wrap at +/-180 and at the poles."""
    a,v,b,w = map(np.radians,(a,v,b,w))
    chord = np.sin((v-w)/2)**2 + np.cos(v)*np.cos(w)*np.sin((a-b)/2)**2
    return np.degrees(2*np.arcsin(np.sqrt(np.clip(chord,0,1))))


def fit(prior_xy, controls, *, fixed=False, initial_grid_heading_deg=None):
    """Fit E,N,local up and heading. Raw caption anchors are not survey control.

    Soft-L1 angular components; a 3 degree residual is comparable to a 40 m map-pin
    displacement. A fixed-position baseline uses the same weights/estimator.
    """
    if len(controls)<3 or len({c.id for c in controls})!=len(controls):
        raise ValueError('at least three distinct controls are required')
    prior_xy=np.asarray(prior_xy)
    xyz=np.array([c.xyz for c in controls])
    obs=np.array([(c.ath,c.atv) for c in controls])
    # Fixed weights for both objectives. Nearby/massive roofs have especially ambiguous
    # centroids; downweight them smoothly without dropping contradictory labels as outliers.
    d0=np.linalg.norm(xyz[:,:2]-prior_xy,axis=1)
    blur=np.degrees(np.arctan2([c.depth_m for c in controls],np.maximum(d0,1)))
    weight=1/np.hypot(1., blur/4.)
    dirs=wrap(np.degrees(np.arctan2(xyz[:,0]-prior_xy[0],xyz[:,1]-prior_xy[1]))-obs[:,0])
    # Source compass only initialises the optimiser. There is deliberately no
    # north residual or bound in the objective; contradictory controls can rotate it.
    if initial_grid_heading_deg is None:
        seed=dirs[np.argmin([np.median(abs(wrap(dirs-v))) for v in dirs])]
    else:
        if not math.isfinite(initial_grid_heading_deg): raise ValueError('bad heading seed')
        seed=initial_grid_heading_deg
    h0=np.median(xyz[:,2]+d0*np.tan(np.radians(obs[:,1])))
    # A drone must be above the roof targets, never at or below one of them.
    low=float(xyz[:,2].max()+.01)
    h0=max(h0, low+1)

    def unpack(x):
        return np.r_[prior_xy,x] if fixed else x

    def residual(x):
        p=unpack(x)
        a,v=project(p,xyz)
        # Along the great circle the horizontal residual shrinks toward the poles.
        aerr=wrap(a-obs[:,0])*np.cos(np.radians((v+obs[:,1])*.5))
        err=np.r_[aerr*weight, (v-obs[:,1])*weight]
        return err if fixed else np.r_[err, (p[:2]-prior_xy)*(3./40.)]
    start=[h0,seed] if fixed else [*prior_xy,h0,seed]
    lower=[low,-np.inf] if fixed else [-np.inf,-np.inf,low,-np.inf]
    result=least_squares(residual,start, bounds=(lower,np.inf),loss='soft_l1',f_scale=3.,
                         ftol=1e-11,xtol=1e-11,gtol=1e-11)
    if not result.success:
        raise ValueError(result.message)
    out=unpack(result.x)
    out[3]%=360.
    return out


def controls_by_scene(root, terrain, scenes, aliases):
    labels={label:b['building_id'] for b in aliases['buildings'] for label in b['labels']}
    lookup={}
    for f in load_layers(root,['buildings'])['buildings']:
        p=f['properties']
        g=project_local(shape(f['geometry']), terrain.origin)
        x,y=g.centroid.coords[0]
        lookup[p['id']] = ((x,y,terrain(x,y)+p['height_m']), .25*math.sqrt(g.area))
    by_scene, exclusions = {}, {}
    for sid,s in scenes.items():
        by_scene[sid], exclusions[sid] = [], {}
        for l in s['links']:
            if 'text' not in l:
                continue
            label=l['text']
            if label in labels:
                ident=labels[label]
                xyz,ambiguity=lookup[ident]
                by_scene[sid].append(Control(label,ident,xyz,float(l['ath']),float(l['atv']),ambiguity))
            else:
                reason=aliases['excluded'].get(label)
                if not reason:
                    reason=next((v for k,v in aliases['excluded_prefixes'].items() if label.startswith(k)),None)
                if not reason:
                    raise ValueError(f'Unclassified aerial label {sid}:{label}')
                exclusions[sid][label]=reason
    return by_scene,exclusions


def rnd(x):
    return round(float(x),4)


def stats(xs):
    xs=np.asarray(xs)
    if not xs.size:
        return {'n':0,'median':None,'p90':None,'rmse':None,'max':None}
    return dict(n=len(xs),median=rnd(np.median(xs)),p90=rnd(np.percentile(xs,90)),
                rmse=rnd(np.sqrt(np.mean(xs**2))),max=rnd(xs.max()))


def cerr(pose, control):
    a,v=project(pose,control.xyz)
    return float(sphere_error(a,v,control.ath,control.atv))


def solve(root=ROOT, *, source_index=None):
    root=Path(root); folder=root/'bindings/panoramas'
    fname=root/'observations/panoramas/scenes.json'
    scenes={s['scene']: s for s in json.loads(fname.read_text())['scenes']
            if s['campus']=='仙林' and s['view']=='air'}
    aliases=json.loads((folder/'aerial-controls.json').read_text())
    if source_index is None:
        source_index=json.loads((folder/'source-index.json').read_text(encoding='utf-8'))
    raw_north=check_source_index(source_index,scenes)
    terrain=CampusTerrain(root)
    cs,exclusions=controls_by_scene(root,terrain,scenes,aliases)
    if any(len(v)<4 for v in cs.values()):
        raise ValueError('not enough unique controls per camera for independent resection holdouts')
    # Compare unmodified catalogue coordinates under three hypotheses on held-out targets.
    comparison={}
    for mode in ('WGS84','GCJ-02','BD-09'):
        errs=[]
        for sid,s in scenes.items():
            prior=geotag_xy(s,terrain.origin,mode)
            compass=heading_from_north(raw_north[sid],prior,terrain.origin)
            for i,c in enumerate(cs[sid]):
                other=cs[sid][:i]+cs[sid][i+1:]
                errs.append(cerr(fit(prior,other,fixed=True,initial_grid_heading_deg=compass),c))
        comparison[mode]=stats(errs)
    winner=min(comparison,key=lambda q:comparison[q]['median'])
    if winner!=source_index['geotag_reference']['datum']:
        raise ValueError(f'geotag frame evidence conflicts with source documentation: {comparison}')
    photo=read_photo_controls(root,terrain,scenes)
    res,poses={},{}
    held,combined,photo_held,photo_fitted,final_caption=[],[],[],[],[]
    for sid,s in scenes.items():
        prior=geotag_xy(s,terrain.origin,winner)
        controls=cs[sid]
        compass=heading_from_north(raw_north[sid],prior,terrain.origin)
        pose=fit(prior,controls,initial_grid_heading_deg=compass)
        fixed_pose=fit(prior,controls,fixed=True,initial_grid_heading_deg=compass)
        caption_pose=pose.copy()
        rows=[]
        samples=[]
        for i,c in enumerate(controls):
            loo=fit(prior,controls[:i]+controls[i+1:],initial_grid_heading_deg=compass)
            samples.append(loo)
            a,v=project(pose,c.xyz)
            err,looe=cerr(pose,c),cerr(loo,c)
            held.append(looe); combined.append(err)
            rows.append({'label':c.label,'id':c.id,'ath_deg':c.ath,'atv_deg':c.atv,
                         'proxy_xyz_m':list(map(rnd,c.xyz)),'centroid_ambiguity_m':rnd(c.depth_m),
                         'residual_deg':rnd(err),'yaw_residual_deg':rnd(wrap(a-c.ath)),
                         'down_residual_deg':rnd(v-c.atv),'loo_residual_deg':rnd(looe)})
        samples=np.array(samples)
        photo_report=None
        method='building-caption-proxies'
        if sid in photo:
            uv,xyz,ids,source=photo[sid]
            trial,base,ins,outs,holdout_poses=fit_photo_checked(uv,xyz,ids,caption_pose)
            # Only supersede the weak, map-labelled solution if held-out physical
            # image controls improve on its observed agreement with the photo.
            use=np.median(outs)<np.median(base) and np.percentile(outs,90)<20
            if use:
                pose=trial; samples=holdout_poses; method='nadir-photo-control'
            photo_report={'used_for_pose':bool(use),'source':source.relative_to(root).as_posix(),
                          'n_authored_features':len(set(ids)), 'caption_only_photo_miss_m':stats(base),
                          'fit_horizontal_miss_m':stats(ins),'withheld_feature_horizontal_miss_m':stats(outs),
                          'method':'Horizontal ray/grade-at-target reprojection residual (not geodetic camera position error). Leave one entire authored feature out; nearby features can share survey or image biases. Only replace caption pose if held median improves and P90 <20 m.'}
            photo_held.extend(outs); photo_fitted.extend(ins)
        poses[sid]=pose
        for row,c in zip(rows,controls):
            row['final_pose_caption_error_deg']=rnd(cerr(pose,c))
            final_caption.append(cerr(pose,c))
        hdev=wrap(samples[:,3]-pose[3]); zdev=samples[:,2]-pose[2]
        # MAD around median subsample solution; absolute deviation about full solution
        # and direct positional shifts are also retained, in different units.
        lonlat=M_TO_WGS(*(pose[:2]+terrain.origin))
        res[sid]=dict(status='estimated',method=method, status_scope='approximate registration; not a surveyed pose',
            source_north_ath_deg=raw_north[sid],initial_grid_heading_deg=rnd(compass),
            photo_control=photo_report,caption_only_pose=[rnd(v) for v in caption_pose],
            catalog_lonlat=[s['lng'],s['lat']],geotag_xy_m=list(map(rnd,prior)),
            xy_m=list(map(rnd,pose[:2])),wgs84_lonlat=[round(v,8) for v in lonlat],
            z_m=rnd(pose[2]),height_agl_m=rnd(pose[2]-terrain(*pose[:2])),heading_deg=rnd(pose[3]),
            geotag_shift_m=rnd(np.linalg.norm(pose[:2]-prior)),
            fixed_pin_control_error_deg=stats([cerr(fixed_pose,c) for c in controls]),
            control_fit_error_deg=stats([v['residual_deg'] for v in rows]),
            control_loo_error_deg=stats([v['loo_residual_deg'] for v in rows]),
            control_loo_rmse_deg=stats([v['loo_residual_deg'] for v in rows])['rmse'],
            loo_position_shift_m=stats(np.linalg.norm(samples[:,:2]-pose[:2],axis=1)),
            loo_heading_mad_deg=rnd(np.median(abs(hdev-np.median(hdev)))),
            loo_height_mad_m=rnd(np.median(abs(zdev-np.median(zdev)))),
            control_proxies=rows,excluded_caption_reasons=exclusions[sid])
    # Never fitted: directions from one air marker to another. No ground links
    # participate in resection or geotag frame selection either.
    peers=[]; peer_down=[]; peer_yaw=[]
    for sid,s in scenes.items():
        errs=[]
        for l in s['links']:
            dest=l['name']
            if dest not in scenes: continue
            a,v=project(poses[sid],poses[dest][:3])
            da,du=wrap(a-float(l['ath'])),v-float(l['atv'])
            err=sphere_error(a,v,float(l['ath']),float(l['atv']))
            errs.append((da,du,err)); peers.append(err); peer_yaw.append(abs(da)); peer_down.append(abs(du))
        res[sid]['peer_bearing_median_abs_deg']=rnd(np.median([abs(d[0]) for d in errs])) if errs else None
        res[sid]['peer_angular_error_deg']=stats([d[2] for d in errs])
    source_paths=['observations/panoramas/scenes.json','bindings/panoramas/aerial-controls.json',
                  'map/layers/campuses.geojson','map/layers/buildings.geojson','map/layers/ways.geojson','map/layers/greens.geojson','map/layers/terrain.geojson']
    # Negative sign expresses panorama heading from geographic north, not north's
    # panorama azimuth. Compare both signs in the grid frame, never fit the compass.
    cmp={'minus':[],'plus':[]}
    for sid,s in scenes.items():
        conv=-grid_bearing_of_true_north(poses[sid][:2],terrain.origin)
        heading=poses[sid][3]; north=raw_north[sid]
        for name,sign in (('minus',-1),('plus',1)):
            cmp[name].append(abs(wrap(sign*north-conv-heading)))
        res[sid]['viewer_north_hint_deg']=north
        res[sid]['viewer_inverse_north_hint_abs_error_deg']=rnd(cmp['minus'][-1])
    source_paths.extend(v[3].relative_to(root).as_posix() for v in photo.values())
    return {'format':'campus-aerial-resection/1','frame':'local EPSG:32650 east,north relative to origin; up relative to authored datum; heading clockwise from UTM grid north, not true north. ath clockwise, atv down-positive.',
            'origin_easting_northing':terrain.origin,'datum_height_m':terrain.datum,
            'source_sha256':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in source_paths},
            'viewer_north_sign_check_abs_error_deg':{k:stats(v) for k,v in cmp.items()},
            'north_initialization':{'source_id':source_index['source_id'],'revision':source_index['revision'],
                                    'tour_xml_sha256':source_index['tour_xml_sha256'],
                                    'method':'grid bearing of a projected 20 m true-north geodesic minus north (ath at geographic north), modulo 360 degrees. Initial heading only; no compass observation or penalty in any fit or held-out fold.'},
            'source_declared_geotag_frame':source_index['geotag_reference']['datum'],
            'source_geotag_reference':source_index['geotag_reference'],
            'geotag_frame_evidence':'The source owner confirmed BD-09 and corrected README.md without changing the pinned observations. The conversion to the authored coordinate frame is approximate; compare all retained independent residuals.',
            'geotag_frame':winner,'fixed_pin_candidate_loo_error_deg':comparison,
            'method':'Building roof centroid + authored height proxy; robust E/N/up/yaw adjustment of approximate geotags under level panorama assumption. Leave one entire building out per scene; withheld air links never used in the fit. No surveyed point labels, roll or pitch correction, or real-camera metre accuracy implied.',
            'control_fit_error_deg':stats(combined),'control_loo_error_deg':stats(held),
            'final_pose_caption_error_deg':stats(final_caption),'nadir_fit_horizontal_miss_m':stats(photo_fitted),
            'nadir_whole_feature_holdout_m':stats(photo_held),
            'unfitted_peer_abs_down_deg':stats(peer_down),'unfitted_peer_abs_yaw_deg':stats(peer_yaw),
            'unfitted_peer_error_deg':stats(peers),'scenes':res}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--check',action='store_true'); args=p.parse_args()
    result=solve(args.root)
    data=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    out=args.root/'bindings/panoramas/aerial.json'
    if args.check:
        if not out.exists() or data!=out.read_text(encoding='utf-8'):
            raise SystemExit('aerial bindings differ; regenerate after reviewing inputs')
    else:
        out.write_text(data,encoding='utf-8',newline='\n')
    print(json.dumps({k:result[k] for k in ('geotag_frame','control_fit_error_deg','control_loo_error_deg',
                                             'unfitted_peer_error_deg','fixed_pin_candidate_loo_error_deg')},ensure_ascii=False))

if __name__=='__main__':
    main()

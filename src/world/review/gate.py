"""Fail-closed, independently annotated per-feature comparisons of actual paired frames."""
from __future__ import annotations
import argparse
import json
import math
import re
from pathlib import Path

from PIL import Image

from .camera import sha, recipe, supported
from .capture import check_clean_game, check_pins

REQUIRED = ('xl_gro_nm','xl_gro_nmgc','xl_gro_xzl','xl_gro_jiao1','xl_gro_tusuguan','xl_gro_n1st')


def checked_point(point, wh):
    if not isinstance(point, list) or len(point)!=2 or not all(math.isfinite(v) and 0<=v<n for v,n in zip(point,wh)):
        raise ValueError('missing or out-of-frame landmark pixel')
    return point


def errors(frame, row, intent, *, baseline=False):
    """Return landmark discrepancies; missing, hidden or unreviewed features never score zero."""
    if row.get('game_sha256') != frame['game_sha256'] or row.get('reference_sha256')!=frame['reference_sha256']:
        raise ValueError('annotation is not for these images')
    valid={'recognizable','unrecognizable'} if baseline else {'recognizable'}
    if row.get('verdict') not in valid or not (row.get('reviewer') or '').strip():
        raise ValueError('awaiting independent recognizable-place judgement')
    features = intent['features']
    if set(row['features'])!=set(features):
        raise ValueError('feature set differs from registered review views')
    out={}
    for label in features:
        mark=row['features'][label]
        wh=(frame['camera']['width'],frame['camera']['height'])
        ref_px=checked_point(mark['reference_px'],wh)
        if baseline and mark.get('state')=='missing':
            out[label]=None
        else:
            out[label]=math.dist(ref_px,checked_point(mark['game_px'],wh))
    return out


def load_frame(directory):
    data=json.loads((directory/'capture.json').read_text())
    if data.get('format')!='world-panorama-frame-v1':
        raise ValueError('not a paired engine capture')
    for basename in ('game','reference','calibration'):
        if sha(directory/f'{basename}.png')!=data[basename+'_sha256']:
            raise ValueError(f'{basename} pixel artifact changed')
    cfg=data['camera']
    if len(data['pins'])!=3 or any(not 0<=r['residual_px']<=3 for r in data['pins']):
        raise ValueError('unverified engine projection')
    with Image.open(directory/'calibration.png') as im:
        pins=check_pins(im, cfg)
    if pins != data['pins']: raise ValueError('calibration readback differs')
    if set(data['faces_sha256'])!=set('frblud'):
        raise ValueError('incomplete raw cube fingerprint')
    with Image.open(directory/'game.png') as im:
        check_clean_game(im, cfg)
    with Image.open(directory/'reference.png') as im:
        if im.size != (cfg['width'], cfg['height']):
            raise ValueError('png size differs from camera')
    return data


def compare(intent, before, after, old_review, new_review):
    if (before['camera']!=after['camera'] or before['reference_sha256']!=after['reference_sha256'] or
        before['faces_sha256']!=after['faces_sha256'] or before['engine_wasm_sha256']!=after['engine_wasm_sha256'] or
        before['launcher_sha256']!=after['launcher_sha256'] or before['browser_version']!=after['browser_version']):
        raise ValueError('camera, photo, engine or browser changed; explicitly re-baseline')
    if before['camera_overlay_sha256']!=after['camera_overlay_sha256']:
        raise ValueError('camera instrumentation changed')
    prev,now=errors(before,old_review,intent,baseline=True),errors(after,new_review,intent)
    if any(old_review['features'][k]['reference_px']!=new_review['features'][k]['reference_px'] for k in prev):
        raise ValueError('immutable photo annotation moved')
    # Marking tolerance (not an image similarity score). Never average away a newly missing object.
    tol=float(intent.get('repeatability_px',0.))
    if not math.isfinite(tol) or not 0<=tol<=3: raise ValueError('invalid marking tolerance')
    regressed=[k for k in prev if prev[k] is not None and now[k]>prev[k]+tol]
    if regressed: raise ValueError('landmark reprojection regressed: '+', '.join(regressed))
    if new_review.get('relative') not in ('unchanged','better'):
        raise ValueError('reviewer observed regression or has not compared versions')
    return {'previous_px':prev, 'current_px':now, 'relative':new_review['relative']}


def pack_consistency(scene_hashes, expected=None):
    values=set(scene_hashes.values())
    if any(not isinstance(v,str) or not re.fullmatch(r'[0-9a-f]{64}',v) for v in values):
        return 'invalid pack_sha256 in capture'
    if len(values)>1: return 'captures from more than one world.pack'
    if expected is not None and values and expected not in values:
        return 'captured pack differs from specified world.pack'
    return None


def evaluate(views, bindings, baselines, candidates, baseline_sha=None, candidate_sha=None):
    report={'status':'blocked','scenes':{}}
    hashes={'baseline':{},'candidate':{}}
    for name in REQUIRED:
        stage='unlocated'
        try:
            if not supported(bindings.get(name,{})):
                raise ValueError('no independently verified camera pose')
            stage='measurements_missing'
            if views[name].get('view_status')!='framed': raise ValueError('panorama reference not framed')
            prior,current=baselines/name,candidates/name
            stage='reference_missing'
            if not (prior/'reference.png').exists() or not (current/'reference.png').exists():
                raise ValueError('no calibrated baseline and candidate pair')
            stage='measurements_missing'
            old,new=load_frame(prior),load_frame(current)
            hashes['baseline'][name]=old['pack_sha256']
            hashes['candidate'][name]=new['pack_sha256']
            expected_controls=bindings[name]['input_sha256']
            if old.get('ground_control_sha256')!=expected_controls or new.get('ground_control_sha256')!=expected_controls:
                raise ValueError('frame does not use registered pose controls')
            if old['faces_sha256']!=views[name]['faces_sha256'] or new['faces_sha256']!=views[name]['faces_sha256']:
                raise ValueError('frame does not use registered reference faces')
            if old['camera']['scene']!=name or new['camera']['scene']!=name: raise ValueError('wrong scene')
            if not views[name]['features']: raise ValueError('no registered salient visual anchors')
            for k in ['ath','atv']:
                if new['camera'][k]!=views[name][k]: raise ValueError('wrong look direction')
            fr=views[name]['frustum']; cam=new['camera']
            if (fr['width'], fr['height'], fr['vfov']) != (cam['width'], cam['height'], cam['vfov_deg']):
                raise ValueError('wrong frustum')
            cfg=recipe(name,bindings[name],views[name]['ath'],views[name]['atv'],**fr)
            if cfg!=new['camera']: raise ValueError('pose changed; explicitly re-baseline')
            a,b=(json.loads((d/'review.json').read_text()) for d in (prior,current))
            errors(old,a,views[name],baseline=True)
            if (b.get('relative')=='worse' or b.get('verdict')=='unrecognizable' or
                any(mark.get('state')=='missing' for mark in b.get('features',{}).values())):
                stage='regression'; raise ValueError('recognition or a registered feature was lost')
            errors(new,b,views[name])
            stage='regression'
            m=compare(views[name],old,new,a,b)
            report['scenes'][name]={'status':'passes',**m}
        except (FileNotFoundError,KeyError,TypeError,ValueError) as e:
            report['scenes'][name]={'status':stage,'reason':str(e)}
    for name,expected in [('baseline',baseline_sha),('candidate',candidate_sha)]:
        reason=pack_consistency(hashes[name],expected)
        if reason: report.setdefault('pack_failures',{})[name]=reason
        if hashes[name] and not reason:
            report[name+'_sha256']=next(iter(hashes[name].values()))
    if not report.get('pack_failures') and all(i['status']=='passes' for i in report['scenes'].values()):
        report['status']='improved' if any(i['relative']=='better' for i in report['scenes'].values()) else 'unchanged'
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('baseline',type=Path); ap.add_argument('candidate',type=Path)
    ap.add_argument('--views',type=Path,default=Path('bindings/panoramas/views.json'))
    ap.add_argument('--bindings',type=Path,default=Path('bindings/panoramas/ground-visual.json'))
    ap.add_argument('--candidate-pack',type=Path,help='require identical digest to this proposed world.pack')
    ap.add_argument('--baseline-pack',type=Path,help='require identical digest to this baseline world.pack')
    a=ap.parse_args()
    bindings=json.loads(a.bindings.read_text())['scenes'] if a.bindings.is_file() else {}
    r=evaluate(json.loads(a.views.read_text())['views'],bindings, a.baseline, a.candidate,
               sha(a.baseline_pack) if a.baseline_pack else None,sha(a.candidate_pack) if a.candidate_pack else None)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    if r['status']=='blocked': raise SystemExit(1)

if __name__=='__main__': main()

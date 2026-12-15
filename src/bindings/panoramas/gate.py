"""Independent registration of the south gate's nadir view against mapped ground corners."""
import argparse
import json
from pathlib import Path
import numpy as np
from shapely.geometry import shape
from src.map.authored import ROOT, load_layers, origin_of, project_local

def corners(geom):
    coords=np.asarray(geom.exterior.coords[:-1]); n=coords[np.argsort(coords[:,1])[-2:]]; s=coords[np.argsort(coords[:,1])[:2]]
    if len(coords)!=4: raise ValueError("Control ring is no longer quadrilateral; re-identify physical corners")
    return dict(NE=n[n[:,0].argmax()],NW=n[n[:,0].argmin()],SE=s[s[:,0].argmax()],SW=s[s[:,0].argmin()])

def registration(root,controls):
    layers=load_layers(root,names=('campuses','waters','greens')); orig=origin_of(layers)
    refs={f['properties']['id']:f for k in ('waters','greens') for f in layers[k]}
    rows=[]
    for row in controls['landmarks']:
        ident=row['feature']; g=project_local(shape(refs[ident]['geometry']),orig)
        pts=corners(g.simplify(.2))
        rows.extend((ident,c,tuple(p),pts[c]) for c,p in zip(row['sequence'],row['xy'],strict=True))
    train=np.array([r[0] in controls['fit'] for r in rows])
    uv=np.asarray([r[2] for r in rows]); xy=np.asarray([r[3] for r in rows])
    # A local affine (6 parameters), not a projective warp fitted to the check corners.
    X=np.column_stack((uv,np.ones(len(uv))))
    A=np.linalg.lstsq(X[train],xy[train],rcond=None)[0]
    residual=np.linalg.norm(X@A-xy,axis=1)
    def stats(mask):
        vals=residual[mask]
        return dict(count=len(vals),rms_m=float(np.sqrt(np.mean(vals**2))),max_m=float(vals.max()))
    return dict(coordinates='EPSG:32650 metres relative to src.map.authored.origin_of',origin_m=orig,
        model='local_affine_1000px',affine_uv1_to_xz=A.tolist(),
        fit=stats(train),holdout=stats(~train),
        features={f:stats(np.array([r[0]==f for r in rows])) for f in sorted({r[0] for r in rows})},
        points={k:(np.array([*p,1])@A).tolist() for k,p in controls['derived_witnesses'].items()})

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--root',type=Path,default=ROOT);args=ap.parse_args()
    controls=json.loads((args.root / 'bindings/panoramas/gate-road-controls.json').read_text(encoding='utf-8'))
    print(json.dumps(registration(args.root,controls),indent=2,ensure_ascii=False))

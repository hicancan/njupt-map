"""Hold out real campus points and test the four frozen camera frusta against the issued tile mask."""
import argparse, json, math, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from shapely.geometry import Point,shape

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
from src.map.authored import load_layers,origin_of,project_local,M_TO_WGS
from regional_viewshed import mosaic


def check(root,cache,prog):
    spec=json.loads((root/'map/terrain-region/index.json').read_bytes()); setting=spec['visibility'];t=spec['tile_m'];h=spec['step_m']
    layers=load_layers(root);o=origin_of(layers);camp=project_local(shape(layers['campuses'][0]['geometry']),o)
    l,b,r,top=camp.bounds;R=setting['frustum_corner_radius_m']+2*t
    a,d=math.floor((l-R)/t)*t,math.floor((b-R)/t)*t
    c,e=math.ceil((r+R)/t)*t,math.ceil((top+R)/t)*t
    x,y=np.meshgrid(np.arange(a,c+h,h),np.arange(d,e+h,h))
    lon,lat=M_TO_WGS(x+o[0],y+o[1]);z=np.rint(mosaic([cache/s['file'] for s in spec['source']['tiles']],lon,lat)*10)*.1
    known=np.zeros(z.shape,bool)
    for j,i,k in spec['tile_rows']:
        known |= (x>=i*t)&(x<=(k+1)*t)&(y>=j*t)&(y<=(j+1)*t)
    def union_eyes(eyes,maxreach):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);np.savez(p/'a',elevation=z.astype('f4'),grid=[a+o[0],e+o[1],h],observers=eyes,reach=maxreach)
            subprocess.run([prog,str(HERE/'viewshed_gdal.py'),str(p/'a.npz'),str(p/'b.npz')],check=True)
            return np.load(p/'b.npz')['visible'].astype(bool)
    eyes=[]
    for u in range(math.floor(l/h)*h,math.ceil(r/h)*h,h):
        for v in range(math.floor(b/h)*h,math.ceil(top/h)*h,h):
            if not camp.covers(Point(u,v)) or (u%64==32 and v%64==32):continue
            eyes.append((u+o[0],v+o[1],setting['eye_m']))
    seen=union_eyes(eyes,setting['frustum_corner_radius_m'])
    def report(mask):
        n=int(mask.sum());miss=np.count_nonzero(mask&~known)
        result={'visible_sample_count':n,'outside_issued_mesh_domain':int(miss),'outside_fraction':round(miss/n,9) if n else None}
        if miss:
            yy,xx=np.where(mask&~known)
            result['missing_xy_bounds_m']=[int(x[yy,xx].min()),int(y[yy,xx].min()),int(x[yy,xx].max()),int(y[yy,xx].max())]
        return result
    result={'spacing_m':h,'heldout_eyes':len(eyes),'heldout_union':report(seen),'fixed_cameras':{}}
    for camera in sorted((HERE/'region-evidence/cameras').glob('*.json')):
        m=json.loads(camera.read_bytes());cx,cy,cz=m['position']; q=np.array(m['quaternion']);q/=np.linalg.norm(q)
        # Inverse unit quaternion maps scene differences into view coordinates.
        q=-q[:3];qw=m['quaternion'][3]/np.linalg.norm(m['quaternion'])
        v=np.stack((x-cx,y-cy,z-spec['vertical_origin_m']-cz),axis=-1)
        tmp=2*np.cross(q,v);v+=qw*tmp+np.cross(q,tmp);depth=-v[:,:,2]
        tan=math.tan(math.radians(m['fov_v_deg']/2));horizontal=tan*m['width']/m['height']
        frustum=(depth>.5)&(depth<=6000)&(abs(v[:,:,0])<=depth*horizontal)&(abs(v[:,:,1])<=depth*tan)
        # The native DSM includes roofs/canopies. Don't put an eye *below*
        # their height: reject impossible exact-camera height rather than
        # silently representing its location as above rooftop.
        zz=float(z[round((cy-d)/h),round((cx-a)/h)])
        eye=cz+spec['vertical_origin_m']-zz
        if eye<=0:result['fixed_cameras'][camera.stem]={'note':'eye is below DSM; use rendered ground/detailed mesh for local occlusion, no valid raster terrain viewpoint','eye_minus_dsm_m':round(eye,3)};continue
        obs=union_eyes([[cx+o[0],cy+o[1],eye]],6000*math.sqrt(1+tan*tan+horizontal*horizontal)+h)
        result['fixed_cameras'][camera.stem]={**report(obs&frustum),'eye_minus_dsm_m':round(eye,3)}
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('raw_dem_dir',type=Path);p.add_argument('--gdal-python',default='python3');args=p.parse_args()
    print(json.dumps(check(ROOT,args.raw_dem_dir,args.gdal_python),indent=2))

"""Select an authored relief extent from the DSM, real campus and complete OSM faces."""
import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from shapely import get_parts, union_all
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import polygonize_full

from src.map.authored import WGS_TO_M, M_TO_WGS


def mosaic(files,lon,lat):
    """Native pixel-is-point bilinear interpolation, including four tile edges."""
    x=(lon-118.)*3600; y=(33.-lat)*3600
    i=np.floor(x).astype('i4');j=np.floor(y).astype('i4')
    u=x-i;v=y-j
    z=np.zeros(x.shape)
    srcs={}
    for p in files:
        im=Image.open(p); sx,sy,_=im.tag_v2[33550]; _,_,_,lo,la,_=im.tag_v2[33922]
        keys=im.tag_v2[34735]
        crs_keys=set(zip(*[iter(keys[4:])]*4))
        if (im.size!=(3600,3600) or abs(sx-1/3600.)>1e-15 or abs(sy-sx)>1e-15
                or (1025,0,1,2) not in crs_keys or (2048,0,1,4326) not in crs_keys):
            raise ValueError('source must be EPSG:4326 pixel-is-point 1 arcsecond DSM')
        ox=round((lo-118)*3600); oy=round((33-la)*3600)
        relevant=(i+1>=ox)&(i<ox+3600)&(j+1>=oy)&(j<oy+3600)
        if relevant.any():
            a=max(ox,int(i[relevant].min())); c=min(ox+3600,int(i[relevant].max())+2)
            b=max(oy,int(j[relevant].min())); d=min(oy+3600,int(j[relevant].max())+2)
            srcs[a,b,c,d]=np.asarray(im.crop((a-ox,b-oy,c-ox,d-oy)),dtype='f4')
        im.close()
    for dx,dy,wgt in ((0,0,(1-u)*(1-v)),(1,0,u*(1-v)),(0,1,(1-u)*v),(1,1,u*v)):
        ii,jj=i+dx,j+dy;seen=np.zeros(x.shape,'?')
        for (a,b,c,d),src in srcs.items():
            used=(ii>=a)&(ii<c)&(jj>=b)&(jj<d)
            z[used]+=wgt[used]*src[jj[used]-b,ii[used]-a];seen|=used
        if not seen.all():raise ValueError('uncovered source elevation sample')
    if not np.isfinite(z).all() or np.min(z)<-32000:raise ValueError('source void')
    return z


def hills(root,origin):
    def geom(name,typ,ref):
        p=root/'observations/spatial'/name
        raw=p.read_bytes()
        data={(i['type'],i['id']):i for i in json.loads(raw)['elements']}
        def line(w):
            points=[data['node',q] for q in w['nodes']]
            a,b=WGS_TO_M([n['lon'] for n in points],[n['lat'] for n in points])
            return LineString(np.stack((np.asarray(a)-origin[0],np.asarray(b)-origin[1]),axis=1))
        feature=data[typ,ref]
        if typ=='way':
            ring=line(feature)
            if not ring.is_ring: raise ValueError('OSM target ring is not closed')
            poly=Polygon(ring)
        else:
            if not all(m['role']=='outer' and m['type']=='way' for m in feature['members']):raise ValueError('unsupported target relation')
            rings,*problems=polygonize_full([line(data['way',m['ref']]) for m in feature['members']])
            if any(not g.is_empty for g in problems):raise ValueError('open or ambiguous OSM hill ring')
            poly=union_all(get_parts(rings))
        return poly,{'osm':f'{typ}/{ref}','name':feature['tags']['name'],'version':feature['version'],
                     'source_file':name,'snapshot_sha256':hashlib.sha256(raw).hexdigest(),'area_m2':round(poly.area,3),
                     'bounds_xy_m':[round(a,3) for a in poly.bounds]}
    return [geom('osm_relation_3694559.json','relation',3694559),
            geom('osm_map_20260930.json','way',1390010005),
            geom('osm_map_20260930.json','way',224938414)]


def choose(root,files,origin,campus,core,tile,step,interpreter):
    eye=1.6;far=6000.;vfov=75.;aspect=21/9
    radius=far*math.sqrt(1+math.tan(math.radians(vfov/2))**2*(aspect**2+1))
    guard=2*tile; stride=64
    l,b,r,t=campus.bounds
    outer=[math.floor((l-radius-guard)/tile)*tile,math.floor((b-radius-guard)/tile)*tile,
           math.ceil((r+radius+guard)/tile)*tile,math.ceil((t+radius+guard)/tile)*tile]
    xaxis=np.arange(outer[0],outer[2]+step,step);yaxis=np.arange(outer[1],outer[3]+step,step)
    x,y=np.meshgrid(xaxis,yaxis);lon,lat=M_TO_WGS(x+origin[0],y+origin[1]); raw=mosaic(files,lon,lat)
    # Quantize before visibility so the delivered field and viewshed share one source.
    z=(np.rint(raw*10)/10.).astype('f4')
    eyes=[]
    for px in range(math.floor(l/stride)*stride,math.ceil(r/stride)*stride,stride):
        for py in range(math.floor(b/stride)*stride,math.ceil(t/stride)*stride,stride):
            if not campus.intersects(box(px,py,px+stride,py+stride)):continue
            cx,cy=px+stride//2,py+stride//2; i=(cx-outer[0])//step;j=(cy-outer[1])//step
            highest=z[j-1:j+2,i-1:i+2].max()
            eyes.append((cx+origin[0],cy+origin[1],float(highest-z[j,i])+eye))
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)/'src.npz';out=Path(tmp)/'out.npz'
        np.savez(src,elevation=z,grid=[outer[0]+origin[0],outer[3]+origin[1],step],observers=eyes,reach=radius+stride/math.sqrt(2))
        subprocess.run([interpreter,str(Path(__file__).with_name('viewshed_gdal.py')),str(src),str(out)],check=True)
        v=np.load(out);visible=v['visible']>0;ver=str(v['version'])
    # The visible outer rim in each azimuth defines the extent, not the school
    # bounding box. Fill in its backslope/valley along that azimuth, keep a
    # neighbouring bin each side and a full tile beyond the observed skyline.
    nsector=180
    def az(x,y):return ((np.arctan2(x,y)+np.pi)*nsector/(2*np.pi)).astype(int)%nsector
    v_x,v_y=x[visible],y[visible];sectors=az(v_x,v_y); reaches=np.zeros(nsector)
    np.maximum.at(reaches,sectors,np.hypot(v_x,v_y));reaches=np.maximum.reduce([reaches,np.roll(reaches,-1),np.roll(reaches,1)])
    targets=hills(root,origin);targetshape=union_all([p for p,_ in targets])
    occupied=set()
    c=box(-core,-core,core,core)
    for i in range(outer[0]//tile,outer[2]//tile):
        for j in range(outer[1]//tile,outer[3]//tile):
            px,py=(i+.5)*tile,(j+.5)*tile
            g=box(i*tile,j*tile,(i+1)*tile,(j+1)*tile)
            if (math.hypot(px,py)<=reaches[az(px,py)]+tile*(1+math.sqrt(.5)) or
                    g.intersects(targetshape) or g.intersects(c)): occupied.add((i,j))
    # Every visible tested cell and named target must physically be included.
    if any((int(a//tile),int(b//tile)) not in occupied for a,b in zip(v_x,v_y)):
        raise ValueError('visibility rim failed to cover a witnessed target')
    domain=union_all([box(i*tile,j*tile,(i+1)*tile,(j+1)*tile) for i,j in sorted(occupied)])
    if not domain.covers(targetshape):raise ValueError('incomplete mapped hills')
    x0,y0,x1,y1=map(int,domain.bounds)
    z=z[(y0-outer[1])//step:(y1-outer[1])//step+1,(x0-outer[0])//step:(x1-outer[0])//step+1]
    runs=[]
    for j in sorted({j for _,j in occupied}):
        cols=sorted(i for i,jj in occupied if jj==j); a=last=cols[0]
        for i in cols[1:]:
            if i!=last+1:runs.append([j,a,last]);a=i
            last=i
        runs.append([j,a,last])
    return z,[x0,y0],runs,{'algorithm':'GDAL ViewshedGenerate GVM_Edge; azimuthal union, continuous radial fill and outward guard',
        'gdal_version':ver,'azimuth_sectors':nsector,'neighbor_sectors_each_side':1,
        'radial_guard_m':tile,'tile_half_diagonal_m':round(tile/math.sqrt(2),3),
        'eye_m':eye,'observer_spacing_m':stride,'max_observer_horizontal_offset_m':round(stride/math.sqrt(2),3),
        'observer_sample_count':len(eyes),'observer_height_rule':'max 3x3 DSM samples across each observer cell plus walking eye height',
        'vertical_fov_deg':vfov,'width_height_ratio_max':aspect,'far_depth_m':far,'frustum_corner_radius_m':round(radius,3),
        'curvature_coefficient':0.,'observable_dsm_points':int(visible.sum()),'sample_m':step,
        'tile_count':len(occupied),'coverage_area_km2':round(domain.area/1e6,5),
        'envelope_area_km2':round(domain.envelope.area/1e6,5),'minimum_sector_reach_m':round(float(reaches.min()),3),
        'maximum_sector_reach_m':round(float(reaches.max()),3),'targets': [m for _,m in targets],
        'limitation':'Sampled DSM visibility, not exhaustive continuous or atmospheric visibility; sub-grid sightlines, roofs/canopy and custom larger FOVs are not certified. Full OSM target faces are compulsory independent of occlusion.',
        'osm_attribution':'© OpenStreetMap contributors; ODbL 1.0 https://www.openstreetmap.org/copyright',
        'osm_copyright':'https://www.openstreetmap.org/copyright','osm_license':'https://opendatacommons.org/licenses/odbl/1-0/'}

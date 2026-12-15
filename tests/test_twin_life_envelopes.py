"""Physical sight lines, support, and exposed heights on the campus model itself."""
import math
from pathlib import Path

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

from src.map.authored import project_local, load_layers
from src.twin.__main__ import load_json, origin_of
from twinview_compile.building import Built, anchored_roof_equipment, build
from twinview_compile.public_halls import front_plane, roof_arc
from twinview_compile.teaching_components import roof_riser

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def campus():
    layers = load_layers(ROOT)
    origin = origin_of(layers)
    forms = {}
    subjects = {'仙林/南四食堂', '仙林/青春剧场'} | {f'仙林/教{i}' for i in range(1,6)}
    for row in load_json(ROOT/'map/layers/building_forms.geojson')['features']:
        p = row['properties']
        if p['building'] not in subjects:
            continue
        g = project_local(shape(row['geometry']),origin)
        forms.setdefault(p['building'],{})[p['id']] = [
            (q,p['base'],p['top']) for q in getattr(g,'geoms',[g])]
    rec = {row['properties']['id']:row['properties'] for row in layers['buildings']}
    return forms, rec, {'components':load_json(ROOT/'twin/vocabulary/components.json')}


def frontmost(built, frame):
    """Intersect actual triangles through a wall-local point, returning the outermost finish."""
    triangles=[]; materials=[]
    for key,part in built.unique.items():
        p=np.array(part.positions).reshape(-1,3,3)
        x, y = p[:,:,0]-frame.x, p[:,:,1]-frame.y
        triangles.append(np.stack([x*frame.tx+y*frame.ty,p[:,:,2],x*frame.nx+y*frame.ny],-1))
        materials += [key]*len(p)
    tri=np.concatenate(triangles); mat=np.array(materials)
    a,b,c=tri[:,0], tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]
    det=b[:,0]*c[:,1]-b[:,1]*c[:,0]; keep=np.abs(det)>1e-8
    a,b,c,det,mat=(q[keep] for q in (a,b,c,det,mat))
    def probe(x,z):
        u,v=x-a[:,0],z-a[:,1]
        t,s=(u*c[:,1]-v*c[:,0])/det,(v*b[:,0]-u*b[:,1])/det
        d=np.where((t>=-1e-8)&(s>=-1e-8)&(s+t<=1+1e-8),a[:,2]+t*b[:,2]+s*c[:,2],-np.inf)
        i=d.argmax()
        return mat[i], d[i]
    return probe


def test_canteen_screen_and_glazed_recess_are_visible_on_the_mapped_masses(campus):
    forms,records,vocab=campus
    grammar=load_json(ROOT/'twin/buildings/南四食堂.json'); key=grammar['id']
    rows=forms[key]
    built=build(grammar,records[key],[r for rs in rows.values() for r in rs],{},[],vocab,rows)
    get=lambda k:next(d for d in grammar['public_hall_details'] if d['kind']==k)
    spec=get('stone-screen'); p,base,top=rows[spec['source_form']][0]
    read=frontmost(built,front_plane(p,spec)); w,j,fin=spec['width_m'],spec['jamb_m'],spec['fin_m']
    cols,levels=spec['grid']; usable=w-2*j
    dz=(top-spec['head_setback_m']-spec['crown_m']-spec['sill_m'])/levels
    for row in range(levels):
        z=spec['sill_m']+dz*(row+.56)
        for i in range(cols):
            mid=-w/2+j+usable*(i+.5)/cols
            mat, d=read(mid,z)
            assert mat=='glass-dark'
            if i:
                m,f=read(mid-usable/(2*cols)+fin*.1,z)
                assert m==spec['material'] and f-d>.5
    # Two neighbouring slabs are separate pieces, not a printed texture pasted over glazing.
    z=top-spec['head_setback_m']-spec['crown_m']*.24
    step=w/round(w/spec['panel_m'])
    joint=-w/2+step*4
    assert read(joint,z)[0]=='granite-grey'
    assert read(joint+.10,z)[0]==spec['material']

    spec=get('glazed-hood'); p,base,top=rows[spec['source_form']][0]
    read=frontmost(built,front_plane(p,spec)); head=.10+spec['height_m']-spec['beam_m']
    inner=spec['width_m']/2-spec['jamb_m']
    for i in range(1,spec['lights']-1):
        u=-inner+2*inner*(i+.5)/spec['lights']
        m,d=read(u,1.55)
        assert m=='glass-dark'
        assert read(u,head-.22)[0]=='glass-dark'
        assert read(u,.10+spec['transom_m'])[0]=='stone-dark-grey'
    jmat,jd=read(spec['width_m']/2-.25,2.3)
    assert jmat==spec['surround'] and jd-d>1.20
    assert read(.4,head+.3)[0]==spec['surround']


def test_red_wall_follows_only_the_curve_and_reveals_a_lower_grey_half_roof(campus):
    forms,_,_=campus
    g=load_json(ROOT/'twin/buildings/青春剧场.json')
    s=g['public_hall_details'][0]; form=forms[g['id']][s['source_form']]
    p,_,top=form[0]
    b=Built(g['id']);roof_arc(b,s,form)
    tri=np.array(b.unique[s['material']].positions).reshape(-1,3,3)
    angle=math.radians(s['axis_from_east_deg'])
    x=tri[:,:,0]-p.centroid.x-s['offset_m'][0]; y=tri[:,:,1]-p.centroid.y-s['offset_m'][1]
    u,v=x*math.cos(angle)+y*math.sin(angle),y*math.cos(angle)-x*math.sin(angle)
    # Nothing red spans the flat joining edge of the D or fills its centre.
    assert not np.any((abs(u)<s['radii_m'][0]-.8)&(abs(v)<.35))
    assert np.ptp(tri[:,:,2])==pytest.approx(s['rise_m'])
    assert s['rise_m']-s['deck_rise_m']>1.5
    deck=np.array(b.unique[s['deck_material']].positions).reshape(-1,3,3)
    plane=deck[np.all(np.isclose(deck[:,:,2],top+s['deck_rise_m']),axis=1)]
    xy=unary_union([Polygon(row[:,:2]) for row in plane])
    rx,ry=(r-s['rim_m'] for r in s['radii_m'])
    assert xy.area==pytest.approx(math.pi*rx*ry/2,rel=.002)
    assert p.buffer(-.6).covers(xy)
    assert any(top+s['deck_rise_m']<=z<top+s['rise_m'] for _,_,z in b.unique['alu-grey'].positions)
    with pytest.raises(ValueError,match='support'):
        roof_arc(Built('misplaced'),{**s,'offset_m':[400,400]},form)


def test_teaching_headhouses_stand_above_coping_and_fit_without_overhanging_or_colliding(campus):
    forms,_,vocab=campus
    # Each building retains its own authored roof rhythm. Teaching 3 has two taller-block
    # headhouses and the school diagram supports two low-wing stair enclosures.
    counts = {1:1, 2:3, 3:4, 4:3, 5:2}
    for i, expected_count in counts.items():
        count=0
        g=load_json(ROOT/'twin/buildings'/f'教{i}.json'); out=Built(g['id'])
        masses=[r for rs in forms[g['id']].values() for r in rs if r[2]-r[1]>=.6]
        anchored_roof_equipment(out,g,masses,vocab)
        envelopes=[]
        for item in out.placements:
            w,d=item.params['w_m'],item.params['d_m']
            lip=.10 if item.component=='roof-headhouse' else 0
            foot=box(-w/2-lip,-d/2-lip,w/2+lip,d/2+lip)
            foot=affinity.translate(affinity.rotate(foot,item.yaw,origin=(0,0),use_radians=True),item.x,item.y)
            envelopes.append((item,foot))
        for item,foot in envelopes:
            if item.component!='roof-headhouse': continue
            count+=1
            h=item.params['h_m']
            assert 3.5<=h<=4.5 and h-g['roof']['parapet_m']-g['roof']['parapet_cap']['height_m']>=3.5
            assert any(z==item.z and p.covers(foot) for p,_,z in masses)
            assert not any(z>item.z and p.intersects(foot) for p,_,z in masses)
            assert all(not other.intersects(foot) for e,other in envelopes if e is not item)
            parts=roof_riser(item.params)
            cap=np.array(parts['coping'].positions).reshape(-1,3,3)
            rings=unary_union([Polygon(t[:,:2]) for t in cap if np.all(np.isclose(t[:,2],h))])
            assert len(rings.interiors)==1 and rings.area<foot.area*.20
        assert count == expected_count, g['id']

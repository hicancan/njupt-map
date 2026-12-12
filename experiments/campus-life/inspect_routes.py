"""Read-only adapters for the official world: no compilation, generation or map writes."""
import hashlib, io, json, tarfile
from pathlib import Path
import numpy as np
import zstandard
from shapely.geometry import Point, shape
from src.map.authored import load_layers,origin_of,project_local

ROOT=Path(__file__).resolve().parents[2]
PREFIX='luanti/games/njupt/mods/campus/'
class Scene:
    def __init__(self,pack):
        data=Path(pack).read_bytes()
        self.sha=hashlib.sha256(data).hexdigest()
        zstd=zstandard.ZstdDecompressor()
        with tarfile.open(fileobj=zstd.stream_reader(data),mode='r|') as t:
            wanted={'campus.json','campus.bin','finished.json','materials.json','landmarks.json','facilities.json','vegetation.json','entry_steps.json'}
            files={m.name[len(PREFIX):]:t.extractfile(m).read() for m in t if m.name.startswith(PREFIX) and m.name[len(PREFIX):] in wanted}
        self.hashes={k:hashlib.sha1(files[k]).hexdigest() for k in ('campus.json','campus.bin','finished.json') if k in files}
        self.h=h=json.loads(files['campus.json']);self.surf=h['surfaces']
        self.materials=json.loads(files['materials.json'])['surface_nodes']
        self.planes={}
        raw=zstd.decompress(files['campus.bin']);i=0
        for name,code in (('ground','<i2'),('water','<i2'),('surf','u1'),('building','<u2'),('base','<i2'),('top','<i2'),('colour','u1')):
            d=np.frombuffer(raw,dtype=code,count=h['w']*h['h'],offset=i).reshape(h['h'],h['w']);i+=d.nbytes;self.planes[name]=d
        f=json.loads(files.get('finished.json', b'{"columns":[],"nodes":{}}')); self.finish={(x,z):(y-.5+f['nodes'][k][1]/8,f['nodes'][k][0]) for x,z,y,k in f['columns']}
        # A cell-centre, single-level probe cannot certify a route on subcell
        # tread boxes or a sloped mesh: require a swept support check there.
        self.complex_support={(x,z) for x,z,_,k in f['columns'] if len(f['nodes'][k])>4}
        for x,z,*_ in json.loads(files.get('entry_steps.json', b'{"clearance":[]}'))['clearance']:
            self.complex_support.add((x,z))
        self.finished_node={(x,z):'campus:'+k for x,z,y,k in f['columns']}
        L=load_layers(ROOT,names=['campuses','places','buildings','entrances','ways','waters','surfaces','greens'])
        o=origin_of(L);assert o==h['origin_easting_northing']
        self.geo={layer:{f['properties']['id']:(f['properties'],project_local(shape(f['geometry']),o)) for f in rows if f.get('geometry')} for layer,rows in L.items()}
    def cell(self,x,z):
        if (x,z) in self.complex_support:
            raise ValueError(f"motion route requires a subcell support audit at {(x,z)}")
        c=lambda k:int(self.planes[k][z-self.h['z0'],x-self.h['x0']])
        top,surf=self.finish.get((x,z),(c('ground')+.5,c('surf')))
        return top,self.surf[surf], c('building') or c('water')!=-32768
if __name__=='__main__':
 import sys,math
 from collections import Counter
 s=Scene(sys.argv[1]);print(s.h['spawn'],s.materials)
 for key in ('2473','2475','2638','2625','1047','2554','2502','0457','0537','0841','0838','0848','1785','011','2543','2544','0837','022','117','004'):
    prop,line=s.geo['ways']['仙林/way/'+key];f=[]
    for i in range(1,int(line.length),2):
       p=line.interpolate(i);x,z=math.floor(p.x),math.floor(p.y); f.append(s.cell(x,z)[1:])
    print(key,prop['kind'],int(line.length),list(Counter(f).items()))
 for place,(p,g) in s.geo['places'].items():
    if p.get('category')=='停车场' and -200<g.x<150 and -860<g.y<-780:
       x,z=int(g.x//1),int(g.y//1);print(place,x,z,[[s.cell(x+i,z+j)[1][0]+('!' if s.cell(x+i,z+j)[2] else '-') for i in [-2,0,2]] for j in [-2,0,2]],min((round(line.distance(g),2),k) for k,(pr,line) in s.geo['ways'].items()))

"""Original metre-proportioned cut-block figures with rigid, independently animated joints."""
import argparse,itertools,json,math,struct,zlib
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]/'world/mods/campus_life'
BASE=['3d4140','c59778','334a50','658a8b','bdb698','364454','2b3034','d1c6ac','94664f','4f716a','94aaa5','adb6aa','986f5e']
def palette(i):
    cs=BASE[:]
    if i:cs[1],cs[2],cs[3],cs[4],cs[9]=('b98566','634a40','9a6959','d0ba9a','625247') if i==1 else ('d2aa8c','435545','88946e','deb785','6d6757')
    im=Image.new('RGB',(len(cs)*4,4))
    for j,c in enumerate(cs):
        rgb=tuple(bytes.fromhex(c))
        for x,y in itertools.product(range(4),repeat=2):im.putpixel((j*4+x,y),tuple(min(255,max(0,v+(-8 if y==3 else (4 if y==0 else 0)))) for v in rgb))
    return im
class Group:
    def __init__(self):self.p=[];self.uv=[];self.idx=[];self.n=[]
    def quad(self,points,mat):
        a,b,c,d=map(np.array,points);n=np.cross(b-a,c-a);n=n/np.linalg.norm(n);i=len(self.p)
        self.idx.extend([i,i+1,i+2,i,i+2,i+3])
        for p,(u,v) in zip([a,b,c,d],[(.17,.18),(.83,.18),(.83,.82),(.17,.82)]):
            self.p.append((p*10).tolist());self.n.append(n.tolist());self.uv.append([(mat+u)/len(BASE),v])
    def solid(self,center,axes,radii,mat):
        a=np.asarray(center); axes=np.asarray(axes)*np.asarray(radii)[:,None]
        for i in range(3):
            j,k=(i+1)%3,(i+2)%3
            for side in [-1,1]:
                p=a+axes[i]*side
                self.quad([p+u*axes[j]+v*axes[k]*side for u,v in [(-1,-1),(1,-1),(1,1),(-1,1)]],mat)
    def box(self,x,y,z,w,h,d,c):self.solid((x,y,z),np.eye(3),(w/2,h/2,d/2),c)
    def rod(self,a,b,w,h,c):
        a,b=np.array(a),np.array(b);t=(b-a)/np.linalg.norm(b-a);v=np.cross([1.,0,0],t)
        if np.linalg.norm(v)<.001:v=np.cross([0,1.,0],t)
        v/=np.linalg.norm(v);u=np.cross(v,t)
        self.solid((a+b)/2,[u,v,t],[w/2,h/2,np.linalg.norm(b-a)/2],c)
def build(cycle):
    nodes=[];gs=[];anim=[];extra=[]
    def group(name,p=(0,0,0),angle=None):
        g=Group();i=len(gs);gs.append(g);nodes.append({'name':name,'mesh':i,'translation':[float(v*10) for v in p]})
        if angle:anim.append((i,angle))
        return g
    def xrot(deg):return [math.sin(math.radians(deg/2)),0,0,math.cos(math.radians(deg/2))]
    body=group('coat-and-satchel')
    lift,z=(-.055,-.065) if cycle else (0,0)
    body.box(0,1.205+lift,z,.422,.505,.239,3);body.box(0,.973+lift,z,.441,.068,.25,2)
    body.box(0,1.468+lift,z,.13,.09,.118,1);body.box(0,1.594+lift,z-.018,.221,.228,.185,1)
    body.box(0,1.708+lift,z,.241,.078,.202,0);body.box(0,1.644+lift,z+.078,.239,.10,.067,0)
    # At hand-shaking distance keep a few original, low-contrast facial planes, not a blank block.
    for side in (-1,1):
        body.box(.049*side,1.611+lift,z-.112,.023,.02,.009,0)
        body.box(.108*side,1.584+lift,z-.008,.018,.045,.046,1)
    body.box(.008,1.545+lift,z-.113,.044,.012,.009,12)
    body.box(0,1.581+lift,z-.119,.046,.046,.027,1)
    body.box(-.081,1.671+lift,z-.077,.064,.059,.072,0)
    body.box(0,1.429+lift,z-.11,.156,.051,.035,7)
    body.box(0,1.201+lift,z+.16,.282,.311,.119,9);body.box(0,1.161+lift,z+.224,.219,.083,.032,4)
    for s in [-1,1]:
        body.box(.13*s,1.32+lift,z-.119,.039,.231,.021,9)
        arm=group('sleeve-'+str(s),(.241*s,1.423+lift,z),None if cycle else [xrot(a*s) for a in [0,22,0,-22,0]])
        if cycle:
            arm.rod((0,0,0),(0,-.23,-.06),.118,.12,3);arm.rod((0,-.23,-.06),(0,-.31,-.253),.093,.099,1)
        else:
            arm.box(0,-.139,0,.127,.284,.138,3);arm.box(0,-.355,-.017,.096,.159,.101,1)
        if cycle:
            # Two-link pedal stroke: ankles follow the crank, knees bend forwards.
            # At rest only the curb-side foot comes down; preserve the other ankle at its pedal.
            ts=[i/8 for i in range(9)]+[2];ky=[];kz=[];an=[];foot=[]
            hip=np.array([.945+lift,z]);length=.432
            for t in ts:
                phase=(0 if t==2 else t)*math.tau+(0 if s==1 else math.pi)
                ankle=np.array([.377+.103*math.cos(phase),.023+.103*math.sin(phase)])
                if t==2 and s==-1:ankle=np.array([.061,.067])
                delta=ankle-hip;dist=np.linalg.norm(delta);norm=delta/dist
                knee=(hip+ankle)/2+np.array([-norm[1],norm[0]])*math.sqrt(max(0,length**2-(dist/2)**2))
                def rot(v):return xrot(math.degrees(math.atan2(-v[1],-v[0])))
                ky.append(rot(knee-hip));kz.append(rot(ankle-knee));an.append([s*.105*10,knee[0]*10,knee[1]*10]);foot.append([s*.105*10,ankle[0]*10,ankle[1]*10])
            upper=group('thigh-'+str(s),(s*.105,*hip));upper.box(0,-length/2,0,.139,length,.143,5);extra.append((len(gs)-1,'rotation',ts,ky))
            lower=group('shin-'+str(s));lower.box(0,-length/2,0,.116,length,.112,5);idx=len(gs)-1;extra.extend([(idx,'translation',ts,an),(idx,'rotation',ts,kz)])
            shoe=group('shoe-'+str(s));shoe.box(0,-.018,-.034,.13,.078,.214,6);shoe.box(0,-.054,-.034,.13,.014,.214,7);extra.append((len(gs)-1,'translation',ts,foot))
            pedal=group('pedal-'+str(s));pedal.box(0,-.067,-.014,.095,.021,.078,0);pf=[q[:] for q in foot];pf[-1]=pf[0];extra.append((len(gs)-1,'translation',ts,pf))
        else:
            leg=group('trouser-'+str(s),(.105*s,.945+lift,z),[xrot(a*s) for a in [0,-21,0,21,0]])
            leg.box(0,-.432,0,.158,.859,.153,5);leg.box(0,-.888,-.039,.163,.107,.243,6);leg.box(0,-.929,-.041,.165,.032,.244,7)
    if cycle:
        for end,cz in [('rear',.515),('front',-.538)]:
            wheel=group(end+'-wheel',(0,.308,cz),[xrot(a) for a in [0,-90,-180,-270,-360]])
            pts=[(0,.281*math.cos(a*math.tau/12),.281*math.sin(a*math.tau/12)) for a in range(12)]
            for a,b in zip(pts,pts[1:]+pts[:1]):wheel.rod(a,b,.06,.052,6)
            for i in [0,2,4]:wheel.rod(pts[i],pts[(i+6)%12],.022,.018,10)
        frame=group('step-through-frame')
        for a,b in [((0,.308,.515),(0,.369,.05)),((0,.369,.05),(0,.81,.11)),((0,.81,.11),(0,.308,.515)),((0,.54,.075),(0,.46,-.28)),((0,.46,-.28),(0,.81,-.43)),((0,.308,-.538),(0,.90,-.445))]:frame.rod(a,b,.054,.054,3)
        frame.rod((0,.90,-.445),(0,1.04,-.318),.034,.034,10);frame.rod((-.243,1.04,-.318),(.243,1.04,-.318),.043,.042,0)
        frame.box(0,.868,.104,.162,.062,.227,8);frame.box(0,.373,.044,.359,.036,.085,6)
        frame.box(0,.637,.506,.175,.027,.289,10)
    doc={'asset':{'version':'2.0'},'scene':0,'scenes':[{'nodes':list(range(len(nodes)))}],'nodes':nodes,'meshes':[],'materials':[{'name':'paint'}],'bufferViews':[],'accessors':[]};buf=bytearray()
    def acc(t,vals,dtype,ct,target=None,mm=False):
        vals=np.asarray(vals,dtype=dtype);i=len(doc['accessors']);buf.extend(bytes((-len(buf))%4));off=len(buf);raw=vals.tobytes();buf.extend(raw)
        view={'buffer':0,'byteOffset':off,'byteLength':len(raw)}
        if target:view['target']=target
        doc['bufferViews'].append(view);ac={'bufferView':i,'componentType':ct,'count':len(vals),'type':t}
        if mm:ac.update(min=np.atleast_1d(vals.min(axis=0)).tolist(),max=np.atleast_1d(vals.max(axis=0)).tolist())
        doc['accessors'].append(ac);return i
    for g in gs:
        pr={'attributes':{'POSITION':acc('VEC3',g.p,'<f4',5126,34962,True),'NORMAL':acc('VEC3',g.n,'<f4',5126,34962),'TEXCOORD_0':acc('VEC2',g.uv,'<f4',5126,34962)},'indices':acc('SCALAR',g.idx,'<u2',5123,34963),'material':0};doc['meshes'].append({'primitives':[pr]})
    times=acc('SCALAR',[0,.25,.5,.75,1],'<f4',5126,mm=True);action={'name':'travel','channels':[],'samplers':[]}
    for i,a in anim:
        action['channels'].append({'sampler':len(action['samplers']),'target':{'node':i,'path':'rotation'}});action['samplers'].append({'input':times,'output':acc('VEC4',a,'<f4',5126),'interpolation':'LINEAR'})
    for i,path,t,values in extra:
        inp=acc('SCALAR',t,'<f4',5126,mm=True);outp=acc('VEC4' if path=='rotation' else 'VEC3',values,'<f4',5126)
        action['channels'].append({'sampler':len(action['samplers']),'target':{'node':i,'path':path}});action['samplers'].append({'input':inp,'output':outp,'interpolation':'LINEAR'})
    doc['animations']=[action];doc['buffers']=[{'byteLength':len(buf)}];j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4);buf.extend(bytes((-len(buf))%4))
    return b'glTF'+struct.pack('<II',2,28+len(j)+len(buf))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(buf),b'BIN\0')+buf
if __name__=='__main__':
    import io
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');a=p.parse_args()
    out={}
    for name,cyc in [('walker',False),('cycle',True)]:out[f'models/campus_life_{name}.glb']=build(cyc)
    for i in range(3):
        b=io.BytesIO();palette(i).save(b,format='PNG');out[f'textures/campus_life_coat_{i}.png']=b.getvalue()
    for name,data in out.items():
        f=ROOT/name
        if a.check:assert f.read_bytes()==data,name
        else:f.parent.mkdir(exist_ok=True);f.write_bytes(data)
    print('assets bytes',sum(map(len,out.values())),'compressible bytes',sum(len(zlib.compress(v,9)) for v in out.values()))

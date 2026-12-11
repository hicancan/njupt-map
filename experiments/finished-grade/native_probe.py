"""Luanti native geometry/readback smoke for an opt-in world pack."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sys,socket,subprocess,os
import numpy as np
from src.world.engine_top import unpack
from src.world.audit import read_columns


def build_request(comparable_pack, scope):
    extract=scope/'luanti/games/njupt/mods/campus/finished.json'
    finish=json.loads(extract.read_bytes())
    header,p=read_columns(comparable_pack, True)
    modified={(x,z) for x,z,*_ in finish['columns']}
    left,top=header['x0'],header['z0']
    cells=[[x,z,int(p['ground'][z-top,x-left]),'finished'] for x,z in sorted(modified)]
    protected=[]
    for tag in ('green','water','steps','paving','grass','building'):
        mat=header['surfaces'].index(tag) if tag!='building' else -1
        selected=(p['surf']==mat)&(p['building']==0) if tag!='building' else p['building']!=0
        jj,ii=np.where(selected)
        nearest=np.argsort((ii+left-58)**2+(jj+top+893)**2)[:4]
        for j,i in zip(jj[nearest],ii[nearest],strict=True):
            if (int(i+left),int(j+top)) in modified: continue
            g=p['water'][j,i] if mat==7 else p['ground'][j,i]
            protected.append([int(i+left),int(j+top),int(g),tag])
    def group(rows):
        xs,zs,ys,_cats=zip(*rows,strict=True)
        return dict(xmin=min(xs)-1,xmax=max(xs)+1,zmin=min(zs)-1,zmax=max(zs)+1,
                    ymin=min(ys)-3,ymax=max(ys)+3,samples=rows)
    a=[68,0,-890]; b=[47,0,-898]
    return {"chunks":[group(cells),*[group([row]) for row in protected]],
            "runs":[dict(label="east-west",a=a,b=b),dict(label="west-east",a=b,b=a)]}


def run(pack, query, output, server):
    with TemporaryDirectory() as d:
        root=Path(d);unpack(pack,root)
        game=root/'luanti';world=game/'worlds/njupt'
        mod=world/'worldmods/grade_probe';mod.mkdir(parents=True)
        (mod/'mod.conf').write_text('name = grade_probe\ndepends = campus\n')
        (mod/'init.lua').write_bytes(Path(__file__).with_name('probe.lua').read_bytes())
        (world/'request.json').write_text(json.dumps(query),encoding='utf8')
        cfg=root/'minetest.conf';cfg.write_text('bind_address = 127.0.0.1\nserver_announce = false\ndedicated_server_step = 0.025\n')
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        env={**os.environ,'LUANTI_USER_PATH':str(game),'MINETEST_USER_PATH':str(game)}
        with output.with_suffix('.log').open('wb') as fh:
            subprocess.run([str(server),'--config',str(cfg),'--port',str(port),'--world',str(world),
                '--gameid','njupt','--logfile',''],env=env,stdout=fh,stderr=subprocess.STDOUT,check=True,timeout=130)
        output.write_bytes((world/'grade-readback.json').read_bytes())


if __name__=='__main__':
    p=ArgumentParser();p.add_argument('before',type=Path);p.add_argument('after',type=Path)
    p.add_argument('server',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--readback-only',action='store_true',help='skip unconnected object sweeps; check actual node definitions')
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory() as tmp:
        unpack(a.after,Path(tmp)); q=build_request(a.after,Path(tmp))
    if a.readback_only: q['runs']=[]
    for pack,name in ((a.before,'base'),(a.after,'candidate')):
        run(pack,q,a.out/f'{name}.json',a.server.resolve())

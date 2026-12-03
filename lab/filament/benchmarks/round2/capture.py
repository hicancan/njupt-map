"""Same source matrices, FOV, dimensions, local date/times and room IDs as the comparison renderer."""
import argparse, hashlib, json, pathlib, subprocess
P=pathlib.Path
parser=argparse.ArgumentParser(); parser.add_argument('--render',type=P,required=True);parser.add_argument('--data',type=P,required=True);parser.add_argument('--material',type=P,required=True);parser.add_argument('--out',type=P,required=True);parser.add_argument('--control',action='store_true');parser.add_argument('--ablations',action='store_true')
args=parser.parse_args(); out=args.out;out.mkdir(parents=True,exist_ok=True);m=json.loads((args.data/'manifest.json').read_text('utf-8'))
rooms=sorted(sorted(range(len(m['rooms'])), key=lambda i:(hashlib.sha256(m['rooms'][i].encode()).digest(),m['rooms'][i]))[:len(m['rooms'])//2])
for name,data in [('all-off',[]),('half-on',rooms)]: (out/(name+'.json')).write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')
shots=[('gate','12:00','all-off','A-南门广场与圆楼'),('teaching','12:00','all-off','B-教学组团俯瞰'),('teaching','17:30','all-off','C-教学组团-1730'),('teaching','20:00','half-on','D-教学组团-2000')]
if args.control: shots.append(('teaching','20:00','all-off','control-off'))
for camera,time,on,name in shots:
    # ASCII staging also works with a Windows ANSI stdout code page.
    key=name.split('-')[0];tmp=out/('capture-'+key+'.png');stats=out/(key+'-details.json')
    subprocess.run([str(args.render.resolve()),'render','--data',str(args.data),'--camera',str(P(__file__).parent/(camera+'.json')),'--material',str(args.material),'--time',f'2026-09-21T{time}:00+08:00','--rooms',str(out/(on+'.json')),'--out',str(tmp),'--stats',str(stats)],check=True)
    tmp.replace(out/(name+'.png'))

if args.ablations:
    for name,cam,hhmm,room,phase in [
        ('shadow-off','teaching','12:00','all-off',0),('ssao-off','teaching','12:00','all-off',0),
        ('bloom-off','teaching','20:00','half-on',0),('water-motion','gate','12:00','all-off',2.3)]:
        subprocess.run([str(args.render.resolve()),'render','--data',str(args.data),'--material',str(args.material),
                        '--camera',str(P(__file__).parent/(cam+'.json')),'--time',f'2026-09-21T{hhmm}:00+08:00',
                        '--rooms',str(out/(room+'.json')),'--phase',str(phase),'--control',name,'--out',str(out/(name+'.png'))],check=True)

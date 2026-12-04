"""Stage the exact two StuDev normalization functions without deploying or modifying a UI.
No downloaded live network is substituted for the graph used by the author build.
Uses Node >=24 with TypeScript erasure. Verify the digest.ts SHA in the QA receipt.
"""
from argparse import ArgumentParser
from pathlib import Path
import hashlib, json, subprocess, tempfile
p=ArgumentParser();p.add_argument('digest_ts',type=Path);p.add_argument('authored',type=Path);p.add_argument('layers',type=Path);p.add_argument('out',type=Path)
args=p.parse_args();b=args.digest_ts.read_bytes();s=b.decode(); get=lambda a,z: s[s.index(a):s.index(z,s.index(a))]
normalizers=get('function centre(', 'async function* searchDocuments(')+get('const round =', 'async function buildCampus(')
preamble="""import {readFile,writeFile,mkdir,copyFile} from 'node:fs/promises';import {join} from 'node:path';
const read = async (f)=>JSON.parse(await readFile(f, 'utf8'));
const [from,layers,out]=process.argv.slice(2);"""
runtime="""
const entities=await read(join(from,'entities.json')), graph=await read(join(from,'network.json'));
if(graph.format!=='wayfind-graph/2')throw Error(graph.format);
const targets=new Set(Object.entries(graph.targets).filter(([,n])=>n.length).map(([k])=>k)), ids=new Set(entities.map(x=>x.id)), mapLevels=new Map();
for(const x of entities)if(x.kind==='floor'&&x.parent&&x.level!=null)mapLevels.set(x.parent,Math.max(mapLevels.get(x.parent)??0,x.level));
await mkdir(out,{recursive:true});
await writeFile(join(out,'entities.json'),JSON.stringify(entities.map(x=>normalizePlace(x,ids,targets,new Map(),mapLevels))));
await writeFile(join(out,'model.json'),JSON.stringify(await buildModel('仙林',from,layers,entities)));
await copyFile(join(from,'network.json'),join(out,'network.json'));
"""
with tempfile.TemporaryDirectory() as tmp:
 path=Path(tmp)/'pair.mts';path.write_text(preamble+normalizers+runtime)
 subprocess.run(['node',str(path),str(args.authored.resolve()),str(args.layers.resolve()),str(args.out.resolve())],check=True)
def sha(b):return hashlib.sha256(b).hexdigest()
print(json.dumps({'digest_ts_sha256':sha(b),'normalized_files':{x:sha((args.out/x).read_bytes()) for x in ('entities.json','network.json','model.json')}},indent=2))

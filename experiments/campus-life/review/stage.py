"""Disposable native player review. Hash guards on real release assets. No P14 pack or site build modifications."""
from pathlib import Path
import io,os,json,tarfile,argparse,hashlib,shutil,subprocess
HERE=Path(__file__).resolve().parent;MOD=HERE.parents[2]/'world/mods/campus_life'
def archive(files):
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w',format=tarfile.USTAR_FORMAT) as t:
        for key,data in sorted(files.items()):
            m=tarfile.TarInfo(key);m.size=len(data);m.mode=0o644;m.mtime=0;t.addfile(m,io.BytesIO(data))
    return subprocess.run(['zstd','-q','-19','-c'],input=buf.getvalue(),capture_output=True,check=True).stdout
def source(mod):
    root='luanti/games/njupt/mods/campus_life/'
    return {root+x.relative_to(mod).as_posix():x.read_bytes() for x in mod.rglob('*') if x.is_file() and x.relative_to(mod).parts[0]!='tools' and x.suffix in ('.txt','.lua','.conf','.json','.glb','.png','.ogg')}
def sha(d):return hashlib.sha256(d).hexdigest()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('dist',type=Path);p.add_argument('new_stage',type=Path);p.add_argument('world_pack',type=Path);a=p.parse_args()
    r=json.loads((a.dist/'world/release.json').read_bytes());expected={'engine':'dfb0b21d11a6fc6f188ba476495ece0f00978352','bridge':'42607dcc11bf82a0be0d833672bbec48196429641bcc425cd3e867cfee93a797'}
    assert all(r[k]==v for k,v in expected.items()) and not a.new_stage.exists();w=a.new_stage/'world';w.mkdir(parents=True)
    r['world']=sha(a.world_pack.read_bytes());assert r['world']=='daf3c5494477fbb2194d32a276a5da5a85150b1b66d49c94c4603249374b703e'
    dest=w/'assets'/r['world'];dest.mkdir(parents=True);os.link(a.world_pack,dest/'world.pack')
    for k,file in [('bridge','bridge.pack'),('engine','luanti.wasm')]:
        d=a.dist/'world/assets'/r[k]
        expected_blob='68c4d44ca20b98c3f0f3b6f7bf3aec66a070f3c3777281549cc6c12a9af07f69' if k=='engine' else r[k]
        assert sha((d/file).read_bytes())==expected_blob;shutil.copytree(d,w/'assets'/r[k],copy_function=os.link)
    (w/'release.json').write_text(json.dumps({k:r[k] for k in ('engine','bridge','world')},separators=(',',':'))+'\n');shutil.copy(HERE/'host.html',w/'index.html')
    product=archive(source(MOD));(w/'life-review.pack').write_bytes(product)
    obs='luanti/worlds/njupt/worldmods/life_review/';(w/'observer.pack').write_bytes(archive({obs+'init.lua':(HERE/'observe.lua').read_bytes(),obs+'nature_observer.lua':(HERE/'nature_observer.lua').read_bytes(),obs+'mod.conf':b'name = life_review\ndepends = campus\noptional_depends = campus_life\n'}))
    print(json.dumps({'release':{k:r[k] for k in ('engine','bridge','world')},'product_bytes':len(product),'product_sha256':sha(product),'observer_bytes':(w/'observer.pack').stat().st_size,'observer_separate':True}))

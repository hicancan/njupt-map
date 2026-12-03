"""Prepare the pinned Filament runtime without installing into the system."""
import argparse, hashlib, json, pathlib, platform, shutil, subprocess, tarfile, urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
TAG='v1.81.0'; REPO='https://github.com/google/filament/releases'
def download(url,path):
    if path.is_file():return
    tmp=path.with_name(path.name+'.partial')
    with urllib.request.urlopen(url,timeout=120) as r,tmp.open('wb') as f:shutil.copyfileobj(r,f)
    tmp.replace(path)
def unpack(url,path,cache):
    if path.is_dir():return
    archive=cache/url.rsplit('/',1)[1];download(url,archive)
    target=path.with_name(path.name+'.partial');target.mkdir(exist_ok=True)
    with tarfile.open(archive,'r:gz') as tf:tf.extractall(target,filter='data')
    target.replace(path)
def main():
    a=argparse.ArgumentParser();a.add_argument('--sdk',type=pathlib.Path);a.add_argument('--cache',type=pathlib.Path,default=ROOT/'out/cache');p=a.parse_args();p.cache.mkdir(parents=True,exist_ok=True)
    out=ROOT/'out/vendor';out.mkdir(parents=True,exist_ok=True);system={'Windows':'windows','Linux':'linux','Darwin':'mac'}[platform.system()]
    if p.sdk: sdk=p.sdk.resolve()
    else:
        native=p.cache/system;unpack(f'{REPO}/download/{TAG}/filament-{TAG}-{system}.tgz',native,p.cache)
        sdk=next(x.parent.parent for x in native.rglob('matc'+('.exe' if system=='windows' else '')))
    web=p.cache/'web';unpack(f'{REPO}/download/{TAG}/filament-{TAG}-web.tgz',web,p.cache)
    for name in ['filament.js','filament.wasm']:shutil.copy2(next(web.rglob(name)),out/name)
    hdr=p.cache/'headers';hdr.mkdir(exist_ok=True)
    for name,url,digest in HEADER_URLS:
        path=hdr/name;download(url,path)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError(f'Header hash mismatch: {name}')
    matc=sdk/'bin'/('matc.exe' if system=='windows' else 'matc')
    for name,flags in [('web',['-p','mobile','-a','opengl']),('native',['-p','desktop','-a','opengl','-a','vulkan'])]:
        subprocess.run([str(matc),*flags,'-o',str(out/f'surface-{name}.filamat'),str(ROOT/'materials/surface.mat')],check=True)
    print(json.dumps({'sdk':str(sdk),'headers':str(hdr),'vendor':str(out)},indent=2))
HEADER_URLS=[
('json.hpp','https://raw.githubusercontent.com/nlohmann/json/v3.11.3/single_include/nlohmann/json.hpp','9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6'),
('stb_image_write.h','https://raw.githubusercontent.com/nothings/stb/f0569113c93ad095470c54bf34a17b36646bbbb5/stb_image_write.h','cbd5f0ad7a9cf4468affb36354a1d2338034f2c12473cf1a8e32053cb6914a05')]
if __name__=='__main__':main()

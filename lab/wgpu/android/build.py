"""Build an offline signed debug APK using existing Android SDK/JDK; no Maven plugins."""
import argparse, os, pathlib, re, shutil, subprocess, tempfile, zipfile
P=pathlib.Path
base=P(__file__).resolve().parent; project=base.parent
args=argparse.ArgumentParser();args.add_argument("--data",type=P,required=True);args.add_argument("--out",type=P,required=True)
v=args.parse_args();data=v.data.resolve();out=v.out.resolve();out.parent.mkdir(parents=True,exist_ok=True)
sdk=P(os.environ["ANDROID_HOME"]);java=P(os.environ["JAVA_HOME"])/"bin"; win=os.name=="nt"
def executable(path,bat=False): return str(path)+(".bat" if bat else ".exe") if win else str(path)
def version_key(p):return tuple(map(int,re.findall(r"\d+",p.name)))
build=max((sdk/"build-tools").glob("*"),key=version_key); platforms=[p for p in (sdk/"platforms").glob("android-*") if (p/"android.jar").is_file()]
android=max(platforms,key=version_key)/"android.jar"
def run(*cmd): subprocess.run(list(map(str,cmd)),check=True)
with tempfile.TemporaryDirectory() as tmp:
    t=P(tmp); assets=t/"assets";shutil.copytree(project/"web",assets);(assets/"data").mkdir()
    for f in ("manifest.json","twin.pack"):shutil.copyfile(data/f,assets/"data"/f)
    classes=t/"classes";classes.mkdir();dex=t/"dex";dex.mkdir()
    run(executable(java/"javac"),"-source","8","-target","8","-encoding","UTF-8","-classpath",android,"-d",classes,base/"CampusActivity.java")
    run(executable(build/"d8",True),"--lib",android,"--min-api","26","--output",dex,*classes.rglob("*.class"))
    run(executable(build/"aapt2"),"link","-o",t/"base.apk","--manifest",base/"AndroidManifest.xml","-I",android,"-A",assets,"-0","pack","--version-code","1","--version-name","0.1")
    with zipfile.ZipFile(t/"base.apk","a") as z:z.write(dex/"classes.dex","classes.dex")
    run(executable(build/"zipalign"),"-f","4",t/"base.apk",t/"aligned.apk")
    # Ephemeral per-build debug identity. Distribute with your own release signing for upgrades.
    run(executable(java/"keytool"),"-genkeypair","-keystore",t/"debug.p12","-storepass","android","-keypass","android","-alias","debug","-dname","CN=Campus Renderer Debug","-keyalg","RSA","-keysize","2048","-validity","1000")
    run(executable(build/"apksigner",True),"sign","--ks",t/"debug.p12","--ks-pass","pass:android","--out",out,t/"aligned.apk")
    run(executable(build/"apksigner",True),"verify","--verbose",out)

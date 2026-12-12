"""Compare an exact base archive, curtain archive, and optional native physics probe files."""
import argparse
import io
import json
from hashlib import sha256
from pathlib import Path
import tarfile
import zstandard

MOD="luanti/games/njupt/mods/campus/"


def files(path):
    b=path.read_bytes()
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(b)) as src:
        with tarfile.open(fileobj=src,mode="r|") as tar:
            return b,{m.name:tar.extractfile(m).read() for m in tar if m.isfile()}


def audit(baseline,candidate,*,native=None):
    old,b=files(baseline)
    new,a=files(candidate)
    r=json.loads(a[MOD+"curtain.json"])
    models={MOD+"models/"+p["model"]+".obj" for p in r["parts"]}
    assert a.keys()-b.keys() == models|{MOD+"curtain.json",MOD+"curtain.lua"}
    assert b.keys() <= a.keys()
    assert {k for k in b if a[k]!=b[k]} == {MOD+"init.lua"}
    assert all(p[1] >= r["source"]["window_m"][2]+.5 and p[0] in (65,66,67) for p in r["veil"])
    assert r["source"]["blocked_before"] == r["source"]["glass_probes"] > 0
    assert r["source"]["blocked_after"] == 0
    assert r["source"]["closed_fraction"] >= .97
    out={"baseline_sha256":sha256(old).hexdigest(),"candidate_sha256":sha256(new).hexdigest(),
         "archive_bytes":len(new),"delta_bytes":len(new)-len(old),"parts":len(models),
         "triangles":sum(p["triangles"] for p in r["parts"]),"targets":len(r["veil"]),
         "column_routes_spawn_stairs_palette_unchanged":True,"aperture":r["source"]}
    if native:
        paths=[native/side/"luanti/worlds/njupt" for side in ("base","candidate")]
        f,g=[(path/"curtain-physical.tsv").read_bytes() for path in paths]
        a,b=[json.loads((path/"curtain-probe.json").read_bytes()) for path in paths]
        assert f==g
        assert a["veils"]==0 and a["mesh"]==0 and 0<b["veils"]<=len(r["veil"]) and b["mesh"]==len(models)
        out.update(native_collision_bytes_sha256=sha256(f).hexdigest(),native_cells=int(a["checked"]),
                   native_veils=int(b["veils"]),native_mounted_assets=int(b["mesh"]))
    return out


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline",type=Path)
    cli.add_argument("candidate",type=Path)
    cli.add_argument("--native",type=Path)
    print(json.dumps(audit(**vars(cli.parse_args())),indent=2,ensure_ascii=False))

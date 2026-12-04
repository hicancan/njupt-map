"""Check private source bytes and the existing model's storey rule; never outputs geometry or EXIF."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()

def check_sources(source, original_dir=None):
    names, digests, floors = set(), set(), Counter()
    for item in source:
        name=item["file"]; sha=item["sha256"]; level=item["floor"]
        need(bool(re.fullmatch(r"IMG_[0-9]{8}_[0-9]{6}\.jpg",name)), "Invalid basename")
        need(name not in names and sha not in digests, "Duplicate input identity")
        need(bool(re.fullmatch("[0-9a-f]{64}",sha)), "Invalid SHA-256")
        need(type(level) is int and level > 0, "Invalid floor")
        if original_dir is not None:
            p=original_dir/name
            need(not p.is_symlink() and p.is_file() and p.stat().st_size>0, "Missing original: "+name)
            need(hash_file(p)==sha, "Hash mismatch: "+name)
        names.add(name); digests.add(sha); floors[level]+=1
    need(len(names)==10 and floors == Counter({1:2,2:2,3:1,4:2,5:3}), "Original coverage changed; re-review sources")
    return dict(sorted(floors.items()))

def model_z(repo,bid):
    # Use the release's map+renderer packages from this checkout's locked Python environment.
    sys.path.insert(0, str(repo.resolve()))
    from src.map.storey_levels import derive_floors
    from src.twin.__main__ import _storey_resolver
    from twinview_compile.building import CAP_M
    def data(path):
        return json.loads((repo/path).read_bytes())
    buildings=data("map/layers/buildings.geojson")["features"]
    f=next(v for v in buildings if v["properties"]["id"] == bid); p=f["properties"]
    forms=[v["properties"] for v in data("map/layers/building_forms.geojson")["features"] if v["properties"]["building"]==bid]
    solid_top=max((a["top"] for a in forms if a["top"]-a["base"]>=CAP_M),default=p["height_m"])
    grammar=data(Path("twin/buildings")/(bid.rsplit("/",1)[-1]+".json"))
    ids=[v["properties"]["level"] for v in derive_floors([f]) if v["properties"]["level"]>0]
    layout=_storey_resolver(grammar,len(ids),solid_top,authored=p.get("storey_heights_m"))
    need(len(layout)==len(ids) and layout[0][0]==0 and all(h>0 for z,h in layout),"Invalid model heights")
    return {"above_ground_floor_ids":ids,"model_solid_top_m":solid_top,"offsets_from_model_seat_m":[round(z,6) for z,_ in layout],
            "basis":"authored storey spans" if "storey_heights_m" in p else "inferred from model grammar; not measured",
            "caveat":"Relative model heights only. This does not check graph or walking support."}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--manifest",type=Path,default=Path(__file__).with_name("source-inventory.json"))
    a.add_argument("--originals",type=Path,help="Optional private original directory; verify exact byte hashes")
    a.add_argument("--repo",type=Path,help="Optional njupt-map checkout; run using its locked Python environment")
    args=a.parse_args(); m=json.loads(args.manifest.read_bytes())
    need(m["schema"]=="indoor-photo-source-inventory/1","Unknown inventory")
    out={"source_counts":check_sources(m["source"],args.originals),"content_sha256_rechecked":args.originals is not None}
    if args.repo:
        out["model"]=model_z(args.repo,m["building"])
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()

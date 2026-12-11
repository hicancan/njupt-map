"""Assemble selected, pinned private cube faces. Run with Pillow; writes outside the map checkout."""
import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
MAP = HERE.parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--index", type=Path, default=HERE / "south-gate-administration.json")
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--fetch-missing", action="store_true",
                    help="hydrate only named blobs using this verified private source's origin")
    a = ap.parse_args()
    source, out = a.source.resolve(), a.out.resolve()
    if out.is_relative_to(MAP) or out.is_relative_to(source):
        ap.error("--out must be outside both Git checkouts")
    index = json.loads(a.index.read_bytes())
    rev = index["source_revision"]
    if not re.fullmatch("[0-9a-f]{40}", rev):
        ap.error("source revision must be a pinned SHA")
    base = ["git", "-C", str(source)]
    def git(*args):
        return subprocess.check_output([*base, *args])
    tour = git("show", f"{rev}:tour.xml")
    if sha256(tour).hexdigest() != index["tour_sha256"]:
        ap.error("private tour does not match the registered source")
    groups = defaultdict(list)
    for s in index["panoramas"]:
        if not re.fullmatch(r"panos/[A-Za-z0-9_]+\.tiles", s["tree"]):
            ap.error("unexpected tile tree")
        for ln in git("ls-tree", "-r", "-z", rev, "--", s["tree"]).split(b"\0"):
            if not ln:
                continue
            meta, path = ln.decode().split("\t", 1)
            pat = re.fullmatch(r"panos/[^/]+/([frblud])/l(\d+)/(\d+)/l\2_\1_\3_(\d+)\.jpg", path)
            if pat is None or int(pat[2]) != s["level"] or pat[1] not in s["faces"]:
                continue
            groups[s["scene"], pat[1]].append((int(pat[3]), int(pat[4]), meta.split()[-1]))
    expected = {(s["scene"], f) for s in index["panoramas"] for f in s["faces"]}
    if set(groups) != expected:
        ap.error(f"missing registered cube faces: {sorted(expected - groups.keys())}")
    ids = sorted({oid for parts in groups.values() for _, _, oid in parts})
    if a.fetch_missing:
        allowed = "https://github.com/hicancan/njupt-panorama"
        origin = git("remote", "get-url", "origin").decode().strip()
        if origin not in {allowed, allowed + ".git"}:
            ap.error("only the registered private origin may fetch")
        for i in range(0, len(ids), 240):
            subprocess.run([*base, "-c", "fetch.negotiationAlgorithm=noop", "fetch",
                            "--quiet", "--no-tags", "--no-write-fetch-head",
                            "--no-recurse-submodules", "--refetch", "--stdin", "origin"],
                           input=("\n".join(ids[i:i+240])+"\n").encode(), check=True)
    out.mkdir(parents=True, exist_ok=True)
    receipt = {}
    for s in index["panoramas"]:
        scene = s["scene"]
        w = s["width"]
        n = (w+511)//512
        dest = out / scene
        dest.mkdir(exist_ok=True)
        faces = list(s["faces"])
        sheet = Image.new("RGB", (640 * 2, 674 * ((len(faces)+1)//2)), "#141b21")
        draw = ImageDraw.Draw(sheet)
        receipt[scene] = {}
        for i, f in enumerate(faces):
            tiles = sorted(groups[scene, f])
            if [(r,c) for r,c,_ in tiles] != [(r,c) for r in range(1,n+1) for c in range(1,n+1)]:
                raise ValueError(f"{scene}/{f}: incomplete or duplicate grid")
            canvas = Image.new("RGB", (w,w))
            for row, col, oid in tiles:
                x,y = 512*(col-1),512*(row-1)
                with Image.open(BytesIO(git("cat-file", "blob", oid))) as tile:
                    if tile.size != (min(512,w-x),min(512,w-y)):
                        raise ValueError(f"{scene}/{f}: bad edge tile")
                    canvas.paste(tile.convert("RGB"), (x,y))
            canvas.save(dest / f"{f}.png")
            receipt[scene][f] = sha256(canvas.tobytes()).hexdigest()
            x,y = (i%2)*640,(i//2)*674
            sheet.paste(canvas.resize((640,640), Image.Resampling.LANCZOS), (x,y))
            yaw = s["faces"][f].get("heading_deg")
            suffix = f"{yaw:.1f} deg grid {s['heading_status']}" if yaw is not None else "see index: no absolute heading"
            draw.text((x+8,y+644),f"{scene}  {f}  {suffix}", fill="white")
        sheet.save(dest/"contact.png")
    (out/"face-rgb-sha256.json").write_text(json.dumps(receipt, indent=2)+"\n")
    print(f"{len(receipt)} scenes, {len(expected)} faces; private output outside both repositories")


if __name__ == "__main__":
    main()

"""Orthographic QA contact sheet from *emitted* OBJ parts; not a Luanti screenshot."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def emitted(mod, item, palette):
    for part in item["parts"]:
        anchor = np.array(part["pos"])[[0, 2, 1]]
        vs, uvs = [], []
        for line in (mod / "models" / (part["model"]+".obj")).read_text().splitlines():
            row = line.split()
            if row[0] == "v":
                x, y, z = map(float, row[1:])
                vs.append(anchor + [-x, z, y])
            elif row[0] == "vt":
                uvs.append(palette.getpixel((int(float(row[1])*palette.width), 8)))
            elif row[0] == "f":
                pairs = [[int(v)-1 for v in ref.split("/")] for ref in row[1:]]
                yield np.array([vs[i] for i, _ in pairs]), uvs[pairs[0][1]]


def render(mod, dest):
    subjects = json.loads((mod/"landmarks.json").read_bytes())["subjects"]
    count = 0
    cellw, cellh = 492, 184
    sheet = Image.new("RGB", (2*cellw, ((len(subjects)+1)//2)*cellh), "#101819")
    palette = Image.open(mod/"textures/campus_landmark_palette.png").convert("RGB")
    canvas = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=15)
    for i, s in enumerate(subjects):
        faces = list(emitted(mod, s, palette))
        p = np.array([t for t, _ in faces])
        if s["subject"].startswith("glyph/"):
            # Parts are spatially split. Preserve reading direction from source winding.
            nx, ny = s["front"]
        else:
            _, v = np.linalg.eigh(np.cov(p[:, :, :2].reshape(-1, 2).T))
            nx, ny = v[:, 0]
            if ny > 0: nx, ny = -nx, -ny
        sky = .0 if s["subject"].startswith("glyph/") else .42
        cs = np.sqrt(1-sky*sky)
        view = np.array([nx*cs, ny*cs, sky])
        right = np.array([-ny, nx, 0])
        up = np.cross(view, right)
        xy = np.stack((p @ right, -p @ up), axis=2)
        lo, hi = xy.min(axis=(0, 1)), xy.max(axis=(0, 1))
        scale = min((cellw-32)/max(hi[0]-lo[0], .001), (cellh-63)/max(hi[1]-lo[1], .001))
        ox, oy = (i%2)*cellw, (i//2)*cellh
        points = (xy-(lo+hi)/2)*scale + [ox+cellw/2, oy+cellh/2+6]
        for j in np.argsort((p @ view).mean(axis=1)):
            tri = p[j]
            norm = np.cross(tri[1]-tri[0], tri[2]-tri[0])
            dot = norm @ view / max(np.linalg.norm(norm), 1e-12)
            tone = .70+.30*abs(dot)
            canvas.polygon([tuple(a) for a in points[j]], fill=tuple(int(c*tone) for c in faces[j][1]))
        label = s["subject"].split("/")
        title = label[1] if label[0]=="glyph" else {"colonnade":"South gate canopy", "site":"Library lawn / I heart NJUPT",
                   "gate":{"北门":"North gate","西门":"West gate","东门":"East gate"}.get(label[-2], "Gateway")}[label[0]]
        canvas.text((ox+12, oy+8), title, fill="#e1e9df", font=font)
        canvas.text((ox+12, oy+cellh-24), f"{len(faces):,} triangles", fill="#a7bcaf", font=font)
        canvas.rectangle([ox,oy,ox+cellw-1,oy+cellh-1], outline="#40504a")
        count += len(faces)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest)
    return count


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mod", type=Path, default=Path("build/world/mods/campus"))
    ap.add_argument("--out", type=Path, default=Path("build/world/review/landmarks.png"))
    args = ap.parse_args()
    print(f"Rendered {render(args.mod, args.out)} triangles to {args.out}")

"""Assemble a four-view review sheet from actual native screenshots (no imagery input)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageChops, ImageStat


NAMES = ("gate-eye", "avenue-eye", "library-approach", "campus-ridge")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("cameras", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    tile = (600, 338)
    sheet = Image.new("RGB", (tile[0]*2, 4*(tile[1]+24)), "#101518")
    draw = ImageDraw.Draw(sheet)
    rows = []
    for n, name in enumerate(NAMES):
        row = {"view": name, "camera_sha256": hashlib.sha256((args.cameras/f"{name}.json").read_bytes()).hexdigest()}
        originals = []
        for i, (label, directory) in enumerate((("before", args.before), ("after", args.after))):
            source = directory/f"{name}.png"
            im = Image.open(source).convert("RGB")
            if im.size != (960, 540):
                raise ValueError(f"{name}: not the frozen resolution")
            originals.append(im)
            row[f"{label}_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
            x, y = i*tile[0], n*(tile[1]+24)
            draw.text((x+8, y+5), f"{name}  |  {label}", fill="white")
            sheet.paste(im.resize(tile, Image.Resampling.LANCZOS), (x,y+24))
        diff = ImageChops.difference(*originals)
        mask = diff.convert("L").point(lambda v: 255 if v >= 4 else 0)
        row["changed_pixels_luma_absolute_difference_ge4_fraction"] = round(ImageStat.Stat(mask).mean[0]/255, 6)
        rows.append(row)
    sheet.save(args.out/"same-camera.webp", quality=84, method=4)
    (args.out/"screens.json").write_text(json.dumps({"time": "2026-06-21T12:00:00+08:00", "grade": "normal",
        "resolution": [960, 540], "input": "native twinview Vulkan render only", "views": rows}, indent=2)+"\n")


if __name__ == "__main__":
    main()

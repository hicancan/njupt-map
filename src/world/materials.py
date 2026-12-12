"""Original seamless metre-scale Luanti tiles and authored world material bindings."""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw

TILE_SIZE = 64
MASONRY = {"paving", "tile", "brick"}
KINDS = MASONRY | {"plain", "asphalt", "stone", "grass", "foliage", "bark", "metal", "glass", "water"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def tile(key, spec):
    pattern = spec["pattern"]
    kind = pattern["kind"]
    if kind not in KINDS:
        raise ValueError(f"{key}: unknown material pattern {kind}")
    base = np.array(ImageColor.getrgb(spec["base_color"]), dtype=float)
    n = TILE_SIZE
    y, x = (np.indices((n, n)) + 0.5) / n
    seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "little")
    noise = np.random.Generator(np.random.PCG64(seed)).uniform(-1, 1, (n, n))
    coarse = (noise + np.roll(noise, 1, 0) + np.roll(noise, 1, 1)) / 3
    grain = noise
    if kind in ("grass", "bark"):
        grain = (noise + 2 * np.roll(noise, 1, 0) + 2 * np.roll(noise, 2, 0)) / 3
    elif kind == "foliage":
        grain = 1.7 * coarse
    elif kind == "asphalt":
        grain = noise * 0.6 + (noise > 0.84) * 1.5
    elif kind == "stone":
        grain = noise * 0.45 + coarse
    elif kind == "metal":
        grain = 0.45 * noise + 0.55 * np.sin(2 * np.pi * 14 * y)
    elif kind == "glass":
        grain = np.cos(2 * np.pi * (x - y)) + 0.15 * noise
    elif kind == "water":
        grain = np.sin(2 * np.pi * (3 * y + 0.2 * np.sin(4 * np.pi * x))) + 0.25 * coarse
    strength = float(pattern.get("variation", {"plain": 0.017, "water": 0.12,
                           "glass": 0.09, "metal": 0.07, "grass": 0.13}.get(kind, 0.1)))
    rgb = base * (1 + strength * grain[:, :, None])
    if kind in MASONRY:
        # A voxel face is one metre. Snap the repeat count to whole tiles per face
        # so neighbouring voxels join; integrate subpixel joints at 4x4 samples.
        width, height = pattern["size_m"]
        nx, ny = max(1, round(1 / width)), max(1, round(1 / height))
        if kind == "brick":
            ny = max(2, 2 * round(ny / 2))
        joint = pattern["joint_m"] / 2
        coverage = np.zeros((n, n), dtype=float)
        for sy in (-.375, -.125, .125, .375):
            v = (y + sy/n) * ny
            offset = 0.5 * (np.floor(v) % 2) if kind == "brick" else 0
            for sx in (-.375, -.125, .125, .375):
                u = (x + sx/n) * nx + offset
                coverage += ((abs(u - np.rint(u)) <= joint * nx) |
                             (abs(v - np.rint(v)) <= joint * ny)) / 16
        grout = np.array(ImageColor.getrgb(pattern["joint_color"]))
        rgb = rgb * (1 - coverage[..., None]) + grout * coverage[..., None]
    img = Image.fromarray(np.uint8(np.clip(np.rint(rgb), 0, 255)))
    if kind in {"water", "glass"}:
        img.putalpha(175 if kind == "water" else 125)
    return img


def way_surface(kind, spec):
    """V1 road-use classes do not change when an authored finish changes."""
    if kind in {"steps", "track"}:
        return {"steps": "steps", "track": "concrete"}[kind]
    return {"walkway": "path", "carriageway": "asphalt"}[spec["family"]]


def appearance(root, building_ids):
    materials = read(root / "twin/vocabulary/materials.json")
    registry = {}
    for key, spec in sorted(materials.items()):
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", key):
            raise ValueError(f"invalid vocabulary key: {key}")
        ident = key.replace("-", "_")
        registry[key] = {"node": f"campus:mat_{ident}", "texture": f"campus_mat_{ident}.png",
                         "kind": spec["pattern"]["kind"]}
    profiles = read(root / "twin/buildings/_profiles/residences.json")
    grammars = {}
    for file in sorted((root / "twin/buildings").glob("*.json")):
        book = read(file)
        if book["id"] in grammars:
            raise ValueError(f"duplicate building grammar {book['id']}")
        grammars[book["id"]] = book
    buildings = {}
    for bid in building_ids:
        if not bid:
            continue
        book = grammars[bid]
        profile = profiles[book["residence_profile"]] if "residence_profile" in book else {}
        fields = {"wall": book.get("wall", profile.get("wall")),
                  "roof": book.get("roof", {}).get("material", profile.get("roof_material"))}
        if not all(key in materials for key in fields.values()):
            raise ValueError(f"{bid}: missing authored material for {fields}")
        buildings[bid] = fields
    rules = read(root / "twin/landscape/ground.json")
    ground = {k: rules["layers"][layer] for k, layer in
              {"grass":"campuses", "green":"greens", "paving":"surfaces", "water":"waters", "concrete":"sports"}.items()}
    for kind, way in rules["ways"].items():
        if not way:
            continue
        key = way["material"]
        semantic = way_surface(kind, way)
        if ground.setdefault(semantic, key) != key:
            raise ValueError(f"column class {semantic} has multiple ground materials; add a material plane")
    for key in [*ground.values(), "concrete-light", "glass-blue"]:
        if key not in materials:
            raise ValueError(f"unknown material: {key}")
    return {"version": 1, "materials": registry, "buildings": buildings, "ground": ground,
            "surface_nodes": {s: {"grass": "default:dirt_with_grass", "water": "default:water_source"}.get(
                s, "campus:" + s) for s in ground},
            "slab": "concrete-light", "glass": "glass-blue"}, materials


def tile_png(image: Image.Image) -> bytes:
    """Use a lossless indexed PNG when the finished RGBA tile fits its palette."""
    rgb = BytesIO()
    image.save(rgb, format="PNG")
    pixels = np.asarray(image.convert("RGBA")).reshape((-1, 4))
    colors, indices = np.unique(pixels, axis=0, return_inverse=True)
    count = len(colors)
    if count > 256:
        return rgb.getvalue()
    indexed = Image.frombytes("P", image.size, indices.astype("u1").tobytes())
    indexed.putpalette(colors[:, :3].flatten().tolist())
    if np.any(colors[:, 3] != 255):
        indexed.info["transparency"] = colors[:, 3].tobytes()
    compact = BytesIO()
    bits = next(x for x in (1, 2, 4, 8) if count <= 2**x)
    indexed.save(compact, format="PNG", optimize=True, bits=bits)
    return compact.getvalue() if compact.tell() < rgb.tell() else rgb.getvalue()


def write_materials(root: Path, mod: Path, building_ids):
    bindings, materials = appearance(root, building_ids)
    dest = mod / "textures"
    dest.mkdir(parents=True, exist_ok=True)
    for key, entry in bindings["materials"].items():
        (dest / entry["texture"]).write_bytes(tile_png(tile(key, materials[key])))
    (mod / "materials.json").write_text(json.dumps(bindings, ensure_ascii=False, sort_keys=True,
                                                  separators=(",", ":")) + "\n", encoding="utf-8")
    return bindings


def contact_sheet(mod: Path, output: Path):
    """Preview actual packed texture files at 2x nearest-neighbour, not a game capture."""
    entries = sorted(read(mod / "materials.json")["materials"].items())
    card_width, card_height = 150, 150
    pic = Image.new("RGB", (6 * card_width, ((len(entries) + 5) // 6) * card_height), "#edeae4")
    draw = ImageDraw.Draw(pic)
    for i, (key, entry) in enumerate(entries):
        x, y = (i % 6) * card_width + 6, (i // 6) * card_height + 4
        with Image.open(mod / "textures" / entry["texture"]) as tex:
            swatch = tex.convert("RGB").resize((128, 128), Image.Resampling.NEAREST)
        pic.paste(swatch, (x, y))
        draw.text((x, y+128), key, fill="#202428")
    output.parent.mkdir(parents=True, exist_ok=True)
    pic.save(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=contact_sheet.__doc__)
    parser.add_argument("mod", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    contact_sheet(args.mod, args.output)

"""Audit the library at the registered 52 s image without loading a source image.

The library-relative view transports the legacy camera with one rigid building.
The second view fits the original nine controls after updating *each* building's
base independently. Lens, pixel observations, masks and model are held fixed.
Neither method establishes a second viewpoint or confirms individual windows.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from twinview_compile.camera_profile import load
from twinview_compile.compare import _project, measure, packed_silhouette, reference_masks
from twinview_compile.pack import COARSE, load_pack, read_packed_section, resolve

ROOT = Path(__file__).resolve().parents[3]
CAM = ROOT / "bindings/cameras/campus/BV1934y1g7zT-52.json"
LIBRARY = "仙林/图书馆"


def get_bases(manifest, blob):
    bases = {}
    for row in read_packed_section(blob, manifest["eager"])[3]:
        if row[10] & COARSE:
            bid, z = manifest["buildings"][row[8]], float(row[2])
            if bid in bases and bases[bid] != z:
                raise ValueError(f"inconsistent coarse-mesh base for {bid}")
            bases[bid] = z
    return bases


def observation_levels(records, bases):
    p = np.array([r["world_m"] for r in records], dtype=float)
    xy = np.array([r["pixel_xy"] for r in records], dtype=float)
    ids = [r["form"].removeprefix("form/").rsplit("/", 1)[0] for r in records]
    p[:, 2] += [bases[k] for k in ids]
    return p, xy, np.array(ids)


def solve_fixed_lens(camera, world, xy):
    def model(x):
        return {**camera, "position":list(x[:3]), "quaternion":list(Rotation.from_rotvec(x[3:]).as_quat())}

    seed = np.r_[camera["position"], Rotation.from_quat(camera["quaternion"]).as_rotvec()]
    def residual(x):
        uv, depth = _project(model(x), world)
        if np.any(depth <= 0):
            raise ValueError("control behind fitted camera")
        return (uv-xy).ravel()
    fit = least_squares(residual, seed, method="lm", ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=500)
    if not fit.success:
        raise RuntimeError(fit.message)
    return model(fit.x)


def rms(cam, world, xy):
    uv, depth = _project(cam, world)
    if np.any(depth <= 0):
        raise ValueError("observation behind camera")
    return float(np.sqrt(np.mean(np.sum((uv-xy)**2, axis=1))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest, blob = load_pack(args.pack)
    pack_file = args.pack/manifest["pack"]
    bases = get_bases(manifest, blob)
    raw = load(CAM)
    same = copy.deepcopy(raw)
    same["position"][2] += bases[LIBRARY]
    controls, xy, cids = observation_levels(raw["controls"], bases)
    held, huv, hids = observation_levels(raw["holdouts"], bases)
    fitted = solve_fixed_lens(same, controls, xy)
    bl = cids != LIBRARY
    library = hids == LIBRARY
    no_lib = solve_fixed_lens(same, controls[bl], xy[bl])
    target, valid = reference_masks(raw)
    library_idx = manifest["buildings"].index(LIBRARY)
    chunks = [c for c in manifest['chunks'] if library_idx in c['buildings']]
    auditorium = "仙林/图书馆-多功能报告厅"
    room_index = manifest["rooms"].index(auditorium)
    palette = read_packed_section(blob, manifest["palette"])
    window_positions = set()
    for chunk in chunks:
        section = read_packed_section(blob, chunk)
        for row in section[3]:
            if row[8] != library_idx or row[9] != room_index:
                continue
            (table, _, _, _), key = resolve(palette, manifest["palette"]["count"], section, row[7])
            material = manifest["materials"][table[key][5]]
            if material.get("emission") == "room":
                window_positions.add(tuple(float(x) for x in row[:3]))
    receipt = {"auditorium_room_linked_window_centres":len(window_positions),"pack_sha256":hashlib.sha256(pack_file.read_bytes()).hexdigest(),
               "manifest_sha256":hashlib.sha256((args.pack/"manifest.json").read_bytes()).hexdigest(),
               "frame_annotation_sha256":hashlib.sha256(CAM.read_bytes()).hexdigest(),
               "dem_origin_m":manifest["vertical_datum"]["origin_m"], "packed_library_base_m":bases[LIBRARY],
               "fit_controls":len(xy), "holdouts":len(huv), "library_only_holdouts":int(library.sum()),
               "withheld_building_fixed_lens_rms_px":rms(no_lib, held[library], huv[library]),
               "withheld_building_note":"Fixed legacy lens; combined dataset's lens is not an independent calibration.",
               "detail_chunks":[{k:c[k] for k in ("id","length","raw_length","buildings")} for c in chunks],
               "pack_bytes":pack_file.stat().st_size, "eager_bytes":manifest["eager"]["length"], "views":{}}
    for name, camera in (("legacy-unadjusted",raw), ("library-relative",same), ("terrain-control-fit",fitted)):
        mask = packed_silhouette(camera,args.pack)
        metrics = measure(mask,target,valid)
        if name != "legacy-unadjusted":
            metrics.update(control_rms_px=rms(camera,controls,xy),holdout_rms_px=rms(camera,held,huv),
                           library_holdout_rms_px=rms(camera,held[library],huv[library]))
        receipt["views"][name] = metrics
        (args.out/(name+".json")).write_text(json.dumps(camera, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        Image.fromarray(mask.astype(np.uint8)*255).save(args.out/(name+"-id.png"))
    (args.out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(receipt,indent=2))


if __name__ == "__main__":
    main()

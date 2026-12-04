"""Test a photographed exterior against mapped, withheld exterior corners; no raw image needed."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
from shapely.geometry import shape
from shapely.ops import transform
from src.map.authored import WGS_TO_M
from src.map.indoor_nav import MAX_PERIMETER_GAP_M

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def pixel_similarity(src_px, dst_m):
    """Fit a proper similarity from image-right/down to metric east/north, with equal weights.

    Returns (scale, angle, translate, project). Caller chooses the controls; this
    function cannot see held-out observations. After the raster Y flip the
    linear part is a rotation times one positive scale: no shear, warp or mirror.
    """
    src = np.asarray(src_px, dtype=float)
    dst = np.asarray(dst_m, dtype=float)
    if (src.shape != dst.shape or src.ndim != 2 or src.shape[1] != 2 or len(src) < 2
            or not np.isfinite(src).all() or not np.isfinite(dst).all()):
        raise ValueError("at least two paired finite XY observations required")
    def raster(v):
        a = np.asarray(v, dtype=float)
        if a.ndim != 2 or a.shape[1] != 2 or not np.isfinite(a).all():
            raise ValueError("finite XY observations required")
        return a[:,0] - 1j * a[:,1]
    a, b = raster(src), dst[:,0] + 1j * dst[:,1]
    mean_a, mean_b = a.mean(), b.mean()
    centered = a - mean_a
    denominator = np.vdot(centered, centered).real
    if denominator <= np.finfo(float).eps:
        raise ValueError("coincident source controls")
    q = np.vdot(centered, b - mean_b) / denominator
    if abs(q) <= np.finfo(float).eps:
        raise ValueError("zero or indeterminate metric scale")
    t = mean_b - q * mean_a
    def project(v):
        w = mean_b + q * (raster(v) - mean_a)
        return np.column_stack((w.real, w.imag))
    return float(abs(q)), float(np.degrees(np.angle(q))), [float(t.real), float(t.imag)], project


def fit_xy(pixel, target, controls, kind):
    """Coordinates are in projected metres relative to one local origin."""
    a = np.column_stack((pixel, np.ones(len(pixel))))
    i = np.asarray(controls)
    if kind == "affine":
        mat, _, rank, _ = np.linalg.lstsq(a[i], target[i], rcond=None)
        if rank != 3:
            raise ValueError("singular affine controls")
        return a @ mat
    if kind != "projective":
        raise ValueError("unknown transform")
    # Fixed h33=1 is safe for this small local plane; no ill-conditioned global WGS numbers.
    A, B = [], []
    for (x, y), (u, v) in zip(pixel[i], target[i], strict=True):
        A.extend(([x,y,1,0,0,0,-x*u,-y*u],[0,0,0,x,y,1,-x*v,-y*v]))
        B.extend((u, v))
    h, _, rank, _ = np.linalg.lstsq(A, B, rcond=None)
    if rank != 8:
        raise ValueError("singular projective controls")
    uv = a @ np.append(h, 1.0).reshape(3,3).T
    if np.any(abs(uv[:,2]) < 1e-8):
        raise ValueError("unbounded result")
    return uv[:,:2] / uv[:,2:]


def metrics(e, idx):
    a = np.asarray(e)[idx]
    return {"rms_m": round(float(np.mean(a*a)**.5), 4), "maximum_m": round(float(np.max(a)),4),
            "each_m":[round(float(v),4) for v in a]}


def evaluate(root=ROOT):
    study = read(HERE/"exterior-registration.json")
    floors = {v["file"]:v["floor"] for v in read(HERE/"source-inventory.json")["source"]}
    features = read(root/"map/layers/buildings.geojson")["features"]
    target = next(v for v in features if v["properties"]["id"] == study["building"])
    geom = transform(WGS_TO_M, shape(target["geometry"]))
    ring = np.array(geom.simplify(.6, preserve_topology=True).exterior.coords[:-1]) - geom.bounds[:2]
    assert len(ring) == 13, "reidentify mapped corners after an outline change"
    order = study["observation_order"]
    sets = study["controls"]
    if order != sum((sets[n] for n in ("end_faces", "additional_courtyard", "withheld_external", "withheld_courtyard")), []):
        raise ValueError("observation order mismatch")
    if len(order) != len(set(order)):
        raise ValueError("control and withheld sets must be disjoint")
    target_xy = ring[order]
    out = {}
    for file, numbers in study["views"].items():
        if floors.get(file) != 1:
            raise ValueError("study requires a first-storey source")
        p = np.asarray(numbers, dtype=float)
        if p.shape != (len(order), 2) or not np.all((p>=0)&(p<study['frame_px'])):
            raise ValueError("pixel observation outside frame")
        runs = {}
        # Do not let control count, held-out points, or an optional interior mark
        # influence the primary four-corner schematic fit.
        for label, count in (("end_faces",4), ("with_courtyard",6)):
            scale, angle, _t, project = pixel_similarity(p[:count], target_xy[:count])
            errors = np.linalg.norm(project(p) - target_xy, axis=1)
            checks = metrics(errors,[6,7,8])
            runs[label+"_similarity"] = {"scale_m_per_normalized_px":round(scale,8),
                "rotation_deg_ccw_from_image_right_to_east_north": round(angle,6),
                "training":metrics(errors,list(range(count))), "held_out_street":metrics(errors,[6,7]),
                "held_out_all":checks,
                "meets_model_edge_tolerance":checks["maximum_m"] <= MAX_PERIMETER_GAP_M}
        for label, size in (("end_faces",4),("with_courtyard",6)):
            for kind in ("affine","projective"):
                result = fit_xy(p,target_xy,list(range(size)),kind)
                errors = np.linalg.norm(result-target_xy,axis=1)
                verified = metrics(errors,[6,7,8])
                runs[label+"_"+kind] = {"training":metrics(errors,list(range(size))),
                    "held_out_street":metrics(errors,[6,7]),"held_out_all":verified,
                    "meets_model_edge_tolerance":verified["maximum_m"] <= MAX_PERIMETER_GAP_M}
        out[file] = runs
    return {"scope":"printed exterior versus mapped exterior; not field truth",
            "model_edge_tolerance_m":MAX_PERIMETER_GAP_M,"views":out}

if __name__ == "__main__":
    print(json.dumps(evaluate(),ensure_ascii=False,indent=2))

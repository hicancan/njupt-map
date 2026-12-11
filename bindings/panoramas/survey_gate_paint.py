"""Reproduce the south-gate road marking from an ignored owner-authorized cube face.

Run via python -m bindings.panoramas.survey_gate_paint to print the audit;
--recipe prints the portable visual recipe instead. The build never reads media.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_closing, map_coordinates
from scipy.signal import find_peaks, peak_widths
from shapely.geometry import shape

from src.map.authored import ROOT, load_layers, origin_of, project_local
from .register_gate_road import registration

CONTROL = Path(__file__).with_name("gate-road-controls.json")


def survey(media, root=ROOT, controls=CONTROL):
    controls = json.loads(controls.read_text())
    source = media / controls["scene"] / (controls["face"] + ".jpg")
    face_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    if face_sha != controls["face_sha256"]:
        raise ValueError("different nadir pixels: check source version and re-identify the corridor")
    reg = registration(root, controls)
    affine = np.asarray(reg["affine_uv1_to_xz"])
    with Image.open(source) as face:
        if face.width != face.height:
            raise ValueError("expected a square cube face")
        source_scale = face.width / 1000
        pixels = np.asarray(face.convert("L"), dtype=float)

    def sample(u, v):
        return map_coordinates(pixels, ((v + .5) * source_scale - .5,
                                        (u + .5) * source_scale - .5), order=1)

    # Image-only picking window in 1000px face coordinates; neighbouring
    # zebras meet its ends at right angles. Average along each white bar,
    # not along the traffic direction. Nadir sample is not a road texture.
    v = np.arange(351., 784., .125)
    u = 866.5 + (v - 355) * .153
    offset = np.arange(-4., 4., .5)[:, None]
    signal = sample(u + offset, v - .18 * offset).mean(axis=0)
    peaks, _ = find_peaks(signal, prominence=46, distance=3/.125)
    if len(peaks)<2:
        raise ValueError("road bands unidentifiable")
    xy = np.column_stack((u[peaks], v[peaks], np.ones(len(peaks)))) @ affine
    span = []
    for idx in peaks:
        delta = np.arange(-17., 17., .1)
        def profile(t):
            return sample(u[idx] + delta, v[idx] - .18*delta + t)
        inside = np.max([profile(t) for t in np.linspace(-1.4, 1.4, 15)], axis=0)
        outside = np.min([profile(t) for t in [-3.1,-2.6,-2.1,2.1,2.6,3.1]], axis=0)
        # Reject bright sidewalk, patch small holes from wear/reflectors.
        mask = binary_closing((inside > 198) & (inside-outside > 48), structure=np.ones(12))
        hits = np.flatnonzero(mask)
        if not len(hits): raise ValueError("paint span not observed")
        span.append((delta[hits[-1]]-delta[hits[0]]) * np.linalg.norm([1,-.18,0] @ affine))
    thickness = peak_widths(signal, peaks, rel_height=.5)[0] * .125 * np.linalg.norm([.153, 1, 0] @ affine)
    layers = load_layers(root, names=("campuses","places"))
    ident = "仙林/南门"
    geom = next(f["geometry"] for f in layers["places"] if f["properties"]["id"] == ident)
    anchor = project_local(shape(geom), origin_of(layers))
    normalized = (v[peaks]-v[peaks[0]]) / (v[peaks[-1]]-v[peaks[0]])
    recipe = {"version": 1, "crossings": [{"anchor": ident,
              "ends_m": np.round(xy[[0,-1]]-[anchor.x,anchor.y], 2).tolist(),
              "span_m": round(float(np.median(span)), 2), "paint_m": round(float(np.median(thickness)), 2),
              "fraction": normalized.round(5).tolist()}]}
    report = dict(face_sha256=face_sha, registration=reg, stripe_count=len(peaks),
                  span_m_p10_p50_p90=np.percentile(span,[10,50,90]).tolist(),
                  thickness_m_p10_p50_p90=np.percentile(thickness,[10,50,90]).tolist(),
                  median_pitch_m=float(np.median(np.linalg.norm(np.diff(xy,axis=0),axis=1))),
                  first_to_last_m=float(np.linalg.norm(xy[-1]-xy[0])))
    return report, recipe


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--media", type=Path, default=ROOT/"observations/panoramas")
    ap.add_argument("--recipe", action="store_true")
    args = ap.parse_args()
    report, recipe = survey(args.media)
    print(json.dumps(recipe if args.recipe else report, indent=2, ensure_ascii=False))

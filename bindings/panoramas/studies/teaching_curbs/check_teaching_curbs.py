"""Replay the two diagnostic ground-camera estimates against authored geometry.

Run from the map checkout:
  python bindings/panoramas/studies/teaching_curbs/check_teaching_curbs.py

This file reads pixel observations and the map; it never writes a runtime pose.
"""
from pathlib import Path
import json
import sys
import hashlib

import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import shape

D = Path(__file__).resolve().parent
ROOT = next((p for p in [Path.cwd(), *D.parents]
             if (p/"src/bindings/panorama_visual.py").is_file()), None)
if ROOT is None:
    raise SystemExit("Run from the njupt-map project root.")
sys.path.insert(0, str(ROOT))
from src.bindings.panorama_air import CampusTerrain
from src.bindings.panorama_visual import basis, cube_ray, plumb_basis, wrap
from src.map.authored import load_layers, project_local


def main():
    terrain = CampusTerrain(ROOT)
    layers = load_layers(ROOT, ("greens", "building_forms"))
    xy = {f["properties"]["id"]: np.asarray(project_local(shape(f["geometry"]), terrain.origin).exterior.coords)
          for features in layers.values() for f in features if shape(f["geometry"]).geom_type == "Polygon"}
    # Aerial grade-ray check uses private source pixels but does not require the imagery.
    stone = json.loads((D / "garden-plinth-air-pair.json").read_bytes())
    air_file = ROOT / "bindings/panoramas/aerial.json"
    if hashlib.sha256(air_file.read_bytes()).hexdigest() != stone["input_aerial_sha256"]:
        raise ValueError("Changed aerial pose input.")
    poses = json.loads(air_file.read_bytes())["scenes"]
    maps = []
    for name, samples in stone["source_rays"].items():
        pose = poses[name]
        C = np.array([*pose["xy_m"], pose["z_m"]])
        B = basis([0, 0, 0, pose["heading_deg"], 0, 0])
        observed = []
        for row in samples:
            d = B @ cube_ray({"face": row["raw_face"], "pixel": row["source_pixel"]}, row["width"])
            if d[2] >= 0:
                raise ValueError("Expected a downward ray to the garden curb.")
            u = d[:2] / (-d[2])
            loc = C[:2]
            for _ in range(20):
                loc = C[:2] + u * (C[2] - float(terrain(*loc)))
            np.testing.assert_allclose(loc, row["dem_intersection_xy_m"], atol=.002)
            observed.append(loc)
        maps.append(np.asarray(observed))
    errors = np.linalg.norm(maps[0] - maps[1], axis=1)
    np.testing.assert_allclose(errors, stone["disagreement_m"], atol=.002)
    print(f"4 shared curb junctions, aerial source gap: {np.median(errors):.3f}/{max(errors):.3f} m")
    for file in sorted(D.glob("*-curb-check.json")):
        rec = json.loads(file.read_bytes())
        for path, expected in rec["authored_inputs_sha256"].items():
            if hashlib.sha256((ROOT/path).read_bytes()).hexdigest() != expected:
                raise ValueError("Changed map geometry; reassess before declaring reproducibility: " + path)
        scene = rec["scene"]
        pitch_roll, vertical_error = plumb_basis(rec["verticals"]["verticals"], 4736)
        w = rec["width"]
        def ray(face, point):
            return cube_ray({"face": face, "pixel": point}, w)
        def score(params, omit=None, details=False):
            x, y, yaw, h = params
            z = float(terrain(x, y)) + h
            B = basis([0, 0, 0, yaw, *pitch_roll])
            by_edge = {}
            for key, pixels in rec["fit_edge_points"].items():
                if key == omit:
                    continue
                line = rec["edge_map"][key]
                m1, m2 = xy[line["feature"]][line["vertex_indices"]]
                direction = m2 - m1
                normal = np.array([-direction[1], direction[0]]) / np.linalg.norm(direction)
                rays = np.array([B @ ray(key.split(":")[1], uv) for uv in pixels])
                u = rays[:, :2] / (-rays[:, 2:])
                loc = [x, y] + (z - float(terrain(*m1))) * u
                for _ in range(3):
                    loc = [x, y] + (z - terrain(loc[:, 0], loc[:, 1]))[:, None] * u
                by_edge[key] = (loc - m1) @ normal
            return by_edge if details else np.hstack(list(by_edge.values()))

        def solve(omit=None):
            return least_squares(lambda p: score(p, omit), [-44, -742, 196 if scene.endswith('a') else 158, 1.6],
                                 bounds=([-64,-800,80,.3], [-25,-684,320,3.]),
                                 x_scale=[8,12,16,1], loss="soft_l1", f_scale=.3,
                                 max_nfev=200).x
        params = solve()
        np.testing.assert_allclose(params, rec["fit"]["params"], atol=1e-4)
        x,y,h,_ = params
        B = basis([0,0,0,h,*pitch_roll]); errors = []
        for ctrl in rec["check_observations"]:
            target = xy[ctrl["feature"]][ctrl["vertex"]] - [x,y]
            a = B @ ray(ctrl["face"], ctrl["pixel"])
            angle = float(wrap(np.rad2deg(np.arctan2(*target) - np.arctan2(*a[:2]))))
            np.testing.assert_allclose(angle, rec["fit"]["check_angle_deg"][ctrl["name"]], atol=.00051)
            errors.append(angle)
        for omitted, report in rec["drop_one_image_edge"].items():
            np.testing.assert_allclose(solve(omitted), report["pose"], atol=.00012)
        print(f"{scene}: pose={params.round(4).tolist()}, holdout median/max={np.median(np.abs(errors)):.3f}/{max(np.abs(errors)):.3f} deg, IV={vertical_error}")
if __name__ == "__main__":
    main()

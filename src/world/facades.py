"""Fit optional authored façade bands and glazing to existing metre shell nodes.

The sidecar only colours occupied outer nodes; it cannot create walls, interiors,
or walkable geometry. Form selectors use canonical map IDs, not world coordinates.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from shapely.geometry import shape

from src.map.authored import load_layers, project_local
from src.map.storey_levels import storey_layout
from .format import read_planes
from .grid import Grid


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def finite(value, low=0, high=10000):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"invalid facade value {value!r}")
    return value


def compile_plan(root: Path, mod: Path):
    """Emit build-local IDs, run-length column masks and relative storey spans."""
    H = read(mod / "campus.json")
    cells = read_planes(mod / "campus.bin", H["w"], H["h"])
    grid = Grid(H["x0"], H["z0"], H["w"], H["h"])
    layers = load_layers(root, names=("buildings", "building_forms"))
    owner = {f["properties"]["id"]: f for f in layers["buildings"]}
    key = {f["properties"]["id"]: f for f in layers["building_forms"]}
    materials = read(root / "twin/vocabulary/materials.json")
    plans = []
    for f in sorted((root / "twin/buildings").glob("*.json")):
        spec = read(f)
        bid, rules = spec["id"], spec.get("world_facade", [])
        if not rules:
            continue
        props = owner[bid]["properties"]
        k = H["building_ids"].index(bid)
        spans = storey_layout(props["levels"], props["height_m"],
                              authored=props.get("storey_heights_m"), profile=spec.get("storeys"))
        available = cells["building"] == k
        for r in rules:
            if set(r) - {"forms", "range_m", "bay_m", "pier_m", "glass", "pier", "band", "solid", "rim"}:
                raise ValueError(f"{bid}: unknown world facade property")
            forms = r.get("forms", [])
            mask = available.copy()
            if forms:
                m = np.zeros(grid.shape, dtype=bool)
                for sign in forms:
                    feature = key[sign]
                    if feature["properties"]["building"] != bid:
                        raise ValueError(f"{bid}: foreign facade form {sign}")
                    m |= grid.mask(project_local(shape(feature["geometry"]), H["origin_easting_northing"]))
                mask &= m
            low, high = (finite(x) for x in r.get("range_m", (0, 100)))
            if low >= high or not mask.any():
                raise ValueError(f"{bid}: empty facade rule")
            row = {"id": k, "range": [low, high], "storeys": [round(z, 4) for z, span in spans]}
            for field in ("glass", "pier", "band", "solid", "rim"):
                if field in r:
                    mat = materials[r[field]]
                    if ((field == "glass") != (mat["pattern"]["kind"] == "glass")):
                        raise ValueError(f"{bid}: wrong facade material role {field}")
                    row[field] = r[field]
            if "solid" in row and ("glass" in row or "bay_m" in r or "pier_m" in r):
                raise ValueError(f"{bid}: solid cannot also be glazed")
            if "solid" not in row:
                bay = finite(r["bay_m"], 2)
                pier = finite(r["pier_m"], 0, bay - 1)
                row["bay"] = bay
                row["post"] = pier
            j, i = np.where(mask)
            row["origin"] = [int(i.min()+grid.x0), int(j.min()+grid.z0)]
            runs = []
            for z in np.unique(j):
                edge = np.diff(np.r_[False, mask[z, :], False]).nonzero()[0].reshape(-1, 2)
                runs.extend([int(z+grid.z0), int(a+grid.x0), int(b+grid.x0)] for a,b in edge)
            plans.append({**row, "runs": runs})
    (mod / "facades.json").write_text(json.dumps({"version": 1, "plans": plans},
                                                separators=(",", ":"))+"\n", encoding="utf-8")
    return plans

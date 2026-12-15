"""Count generic canopy evidence and independent placements on the same authored scene.

Run from the repository root with the candidate twinview compile package
on PYTHONPATH. The counting wrapper intercepts the production compiler's
actual planting call, before meshes are baked; it does not fit a camera or
modify author data. Inputs are identical except for the explicit cover gate.
"""
from collections import Counter
from copy import deepcopy
import json
import hashlib
from pathlib import Path

from shapely import STRtree, union_all
from shapely.geometry import shape
import twinview_compile.compiler as compiler


def main():
    # Permit `python bindings/land-cover/planting_gate.py` from a clean checkout.
    import sys
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    from src.twin.__main__ import main as compile_map
    from src.map.authored import project_local, load_layers, origin_of

    layers = load_layers(root)
    origin = origin_of(layers)
    greens = [(project_local(shape(f["geometry"]), origin), f["properties"]) for f in layers["greens"]]
    index = STRtree([p for p, _ in greens])
    plant = compiler.plant

    def record(*args, **kwargs):
        old = list(args)
        old[3] = deepcopy(old[3])
        del old[3]["greens"]["tree_covers"]
        before, after = plant(*old, **kwargs), plant(*args, **kwargs)
        def values(items):
            profile = Counter(p['rule'] for _, p in items)
            allocated = Counter()
            for xy, props in items:
                if props['rule'] != 'green':
                    continue
                cover = {greens[i][1].get('cover', 'unknown') for i in index.query(xy, predicate="intersects")}
                allocated["+ ".join(sorted(cover)) or "outside"] += 1
            return {"total": len(items), "rules": dict(sorted(profile.items())), "grove_trunks_by_cover": dict(sorted(allocated.items()))}
        model = {"baseline": values(before), "candidate": values(after)}
        def signature(items, rule):
            records = sorted((p.x, p.y, sorted(props.items())) for p, props in items if props["rule"] == rule)
            return hashlib.sha256(json.dumps(records, separators=(",", ":")).encode()).hexdigest()
        model["independent_rules_identical"] = {
            r: signature(before, r) == signature(after, r)
            for r in sorted(model["baseline"]["rules"]) if r != "green"
        }
        # These are deterministic illustrative plantings, not surveyed tree
        # identities. Use the nearest displacement of each candidate position;
        # do not assume the point with the same output index is the same tree.
        beds = union_all([g for _, g, _ in kwargs["front_beds"]])
        before_beds = [p for p, props in before if props["rule"] == "forecourt"]
        after_beds = [p for p, props in after if props["rule"] == "forecourt"]
        previous = STRtree(before_beds)
        nearest = [p.distance(before_beds[previous.nearest(p)]) for p in after_beds]
        model["forecourt_positions"] = {
            "unchanged_xy": sum(d < 1e-8 for d in nearest),
            "changed_xy": sum(d >= 1e-8 for d in nearest),
            "max_distance_to_nearest_old_m": round(max(nearest, default=0.), 4),
            "outside_authored_bed": sum(not beds.covers(p) for p in after_beds),
        }
        print(json.dumps(model, indent=2))
        raise Done
    class Done(Exception):
        pass
    compiler.plant = record
    try:
        compile_map()
    except Done:
        pass
    finally:
        compiler.plant = plant

if __name__ == "__main__":
    main()

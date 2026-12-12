"""Bind a painted elevation to real vertical faces; never replace walk geometry."""
import json

from src.map.authored import ROOT


def bind_risers(data, entries, seat):
    author = json.loads((ROOT / "world-three/authors/library_risers.json").read_bytes())
    entry = next((e for e in entries if e.id == author["entry_id"]), None)
    if entry is None:
        return
    group, = (g for g in data["groups"] if g["id"] == entry.material)
    # The ground prefix is sacrosanct. Match using the installed vertices,
    # not assumptions about emission order or a box that could catch cheeks.
    xyz = data["positions_enu"]
    ids = group["indices"]
    faces = {}
    by_point = {}
    for i in range(group["ground_triangles"], len(ids)//3):
        faces[i] = ids[3*i:3*i+3]
        for v in faces[i]:
            by_point[tuple(xyz[3*v:3*v+3])] = v

    rows, triangles = [], []
    for edge, bottom, top in entry.support_profile(seat(entry.owner))["edges"]:
        # Positive V is toward the left when ascending. Row order is
        # bottom-left, bottom-right, top-left, top-right as seen from the toe.
        row = [by_point.get(tuple(round(q, 9) for q in (*xy, z)))
               for z in (bottom, top) for xy in reversed(edge.coords)]
        found = [i for i, tri in faces.items() if set(tri).issubset(row)]
        if len(found) != 2 or set(row) != {v for i in found for v in faces[i]}:
            raise ValueError(f"missing or ambiguous vertical faces: {entry.id}")
        rows.append(row)
        triangles.extend(found)
    if not rows or len(rows) != entry.tiers:
        raise ValueError(f"incomplete mural: {entry.id}")
    data["riser_paint"] = dict(material_id=entry.material, rows=rows, triangles=triangles, **author)

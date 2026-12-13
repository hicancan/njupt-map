"""Attach original finishes to the existing South Gate paving, never to support geometry."""
import json

from shapely import get_parts
from shapely.affinity import affine_transform
from shapely.geometry import box

from compile import ROOT
from src.map.gateway_scene import plan_frame


def plaza_finishes(scene, patches, basin):
    author = json.loads((ROOT / "world-three/authors/south_gate_paving.json").read_bytes())
    selected, = [patch for patch in patches if patch.key == author["source_id"]]
    faces = tuple(selected.faces)
    if len(faces) != 2:
        raise ValueError("expected the authored stone field and transverse inlay")
    (field, _), (band, _) = faces
    uv, transform = plan_frame(basin)
    u, minus_v, v, _, e, n = transform
    inverse = (u, v, minus_v, u, -e*u-n*v, -e*minus_v-n*u)
    west, _, east, _ = uv.bounds
    _, near, _, far = affine_transform(selected.footprint, inverse).bounds
    # Include the registered cross-path through the apron in the color treatment
    # only where it cuts the same basin-oriented stone rectangle. The actual
    # material/ground mesh already clips out the planted verge and carriageways.
    envelope = affine_transform(box(west, near, east, far), transform)
    transverse = scene.materials["paving-grey"]["pattern"]
    base = scene.materials[field]["pattern"]

    def spec(material, kind, mask, pattern, stone, joint, inlay=None):
        rings = [{"outer": list(p.exterior.coords)[:-1],
                  "holes": [list(r.coords)[:-1] for r in p.interiors]} for p in get_parts(mask)]
        return dict(source_id=author["source_id"], material_id=material, kind=kind,
                    rings_en=rings, origin_en=[e, n], axis_en=[u, v],
                    pattern={**pattern, "joint_color": joint}, stone_color=stone,
                    inlay=inlay)

    longitudinal = author.get("dark_inlay")
    return [
        spec(field, "field", faces[0][1], base, author["main_stone"],
             author["main_joint"], longitudinal),
        spec("paving-grey", "cross-path", envelope, transverse, author["main_stone"],
             author["main_joint"], longitudinal),
        spec(band, "transverse-band", faces[1][1], base, author["band_stone"],
             author["band_joint"]),
    ]

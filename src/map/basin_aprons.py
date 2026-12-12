"""Witnessed paving south of a basin; no grade, navigation or water edits."""
from dataclasses import dataclass
import json

from shapely import union_all
from shapely.affinity import affine_transform
from shapely.geometry import box, shape

from .gateway_scene import plan_frame


@dataclass(frozen=True)
class BasinApron:
    key: str
    footprint: object
    faces: tuple


def apron(spec, *, layers, local, materials, ways):
    def resolve(layer,key):
        hits = [local(shape(row["geometry"])) for row in layers[layer]
                if row["properties"]["id"] == key and row["geometry"]]
        if len(hits) != 1:
            raise ValueError(f"{spec['id']}: expected one basin apron anchor {key}")
        return hits[0]

    basin = resolve("waters",spec["basin"])
    verge = resolve("greens",spec["foreground_verge"])
    uv, transform = plan_frame(basin)
    lo,south,hi,_ = uv.bounds
    depth,inset,coping,verge_gap = (spec[k] for k in
                                    ("south_depth_m","side_inset_m","coping_setback_m","verge_setback_m"))
    band_lo,band_hi = spec["band_from_basin_south_m"]
    field,band = (spec[k] for k in ("field_material","band_material"))
    if not (4 <= depth <= 14 and .05 <= inset <= .75 and 0 <= coping <= .85 and
            .15 <= verge_gap <= .85 and coping < band_lo < band_hi < depth and
            0.15 < band_hi-band_lo < 1 and field != band and field in materials and band in materials):
        raise ValueError("invalid witnessed basin apron bounds or materials")

    land = affine_transform(box(lo+inset,south-depth,hi-inset,south),transform)
    if land.distance(verge) > 1.:
        raise ValueError("basin apron does not adjoin its mapped foreground verge")
    protected = [basin.buffer(coping),verge.buffer(verge_gap)]
    for layer in ("waters","greens","buildings"):
        for f in layers[layer]:
            if not f["geometry"] or f["properties"]["id"] in {spec["basin"],spec["foreground_verge"]}:
                continue
            geom = local(shape(f["geometry"]))
            if geom.distance(land) <= verge_gap:
                protected.append(geom.buffer(verge_gap))
    for f in layers["ways"]:
        style = ways.get(f["properties"]["kind"])
        if not style or not f["geometry"]:
            continue
        centre = local(shape(f["geometry"]))
        # Keep the mapped north/south vehicle lanes *and* the transverse path.
        width = style["width_m"]/2
        if centre.distance(land) <= width:
            protected.append(centre.buffer(width,cap_style="flat"))
    footprint = land.difference(union_all(protected))
    inset_band = affine_transform(box(lo,south-band_hi,hi,south-band_lo),transform)
    warm = footprint.intersection(inset_band)
    if footprint.area < 30 or warm.area <= 0:
        raise ValueError("no supported basin apron remains after safeguarding existing features")
    return BasinApron(spec["id"],footprint,((field,footprint.difference(warm)),(band,warm)))


def aprons(root,layers,local,materials):
    path = root/"twin/landscape/basin-aprons.json"
    if not path.is_file():
        return
    rules = json.loads((root/"twin/landscape/ground.json").read_bytes())["ways"]
    for spec in json.loads(path.read_bytes()):
        yield apron(spec,layers=layers,local=local,materials=materials,ways=rules)

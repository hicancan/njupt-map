"""Photo-supported ivory and blue finish on the existing west booth recess."""
import json

from twinview_compile.mesh import Part

from compile import ROOT
from src.map.gateway_scene import plan_frame


def west_gatehouse_finish(scene, house):
    cfg = json.loads((ROOT/"world-three/authors/west_gatehouse.json").read_bytes())
    if cfg["owner"] != house.name:
        raise ValueError("west booth finish owner no longer matches map")
    records = json.loads((ROOT/"twin/landscape/gatehouses.json").read_bytes())
    spec, = [q for q in records if q["id"] == cfg["owner"]]
    basin = scene.polygon(scene.lookup("waters", spec["anchor_basin"]))
    _, (a,b,d,e,u,v) = plan_frame(basin)
    room, recess = max(
        ((room, cut) for room in spec["rooms"] for cut in room.get("recesses", ())
         if cut["face"] == "east"), key=lambda item:item[1]["height_m"][1])
    if recess["depth_m"] <= .07:
        raise ValueError("closed glazing needs room behind the existing jamb")
    x_plane = room["bounds_m"][2]-.055
    n0,n1 = recess["span_m"]
    n0,n1 = n0+.05,n1-.05
    lo,hi = recess["height_m"]
    sill,head = [cfg["glazing"][k] for k in ("from_bottom_m","head_m")]
    if not lo+.05 < sill < head < hi-.05:
        raise ValueError("closed glazing must fit the mapped blind recess")

    renamed = {"tile-white":"booth-ivory-square", "glass-blue":"booth-reflecting-blue",
               "paint-dusty-blue":"booth-painted-panel", "alu-grey":"booth-window-metal"}
    saved = {renamed.get(k,k): list(p) for k,p in house.surfaces.items()}
    uv = {renamed.get(k,k): list(p) for k,p in house.uv_m.items()}
    parts = {k:Part(k) for k in cfg["finishes"] if k!="booth-ivory-square"}
    # The southern annex's old painted header becomes the continuous top
    # light; the low painted kickplate stays opaque. Keep the original quads.
    panel = "booth-painted-panel"
    glass = "booth-reflecting-blue"
    annex, = [room["glazed_panel"] for room in spec["rooms"] if "glazed_panel" in room]
    header = annex["glass_m"][1]
    panels, coords = saved[panel], uv[panel]
    saved[panel], uv[panel] = [], []
    for i in range(0,len(panels),3):
        tri, tex = panels[i:i+3], coords[i:i+3]
        key = glass if min(p[2] for p in tri) >= header-.000001 else panel
        saved[key].extend(tri)
        uv[key].extend(tex)

    def quad(material,nlo,nhi,zlo,zhi,front=0):
        x = x_plane+front
        def xyz(n,z):
            return a*x+b*n+u,d*x+e*n+v,z
        parts[material].quad(xyz(nlo,zlo),xyz(nhi,zlo),xyz(nhi,zhi),xyz(nlo,zhi),
                             (nlo,zlo),(nhi,zlo),(nhi,zhi),(nlo,zhi))

    quad("booth-painted-panel",n0,n1,lo+.05,sill)
    quad("booth-reflecting-blue",n0,n1,sill,head)
    for i in range(cfg["glazing"]["columns"]+1):
        n = n0+(n1-n0)*i/cfg["glazing"]["columns"]
        quad("booth-window-metal",max(n0,n-.032),min(n1,n+.032),sill,head,.008)
    for i in range(cfg["glazing"]["rows"]+1):
        z = sill+(head-sill)*i/cfg["glazing"]["rows"]
        quad("booth-window-metal",n0,n1,max(sill,z-.03),min(head,z+.03),.01)
    for k,p in parts.items():
        saved.setdefault(k,[]).extend(p.positions)
        uv.setdefault(k,[]).extend(p.uvs)
    return saved,uv,cfg["finishes"]

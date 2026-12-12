"""An authored entrance vignette in metres, not an inferred indoor floor plan."""
from dataclasses import dataclass, field
import json
import math

import numpy as np
from shapely.geometry import MultiPoint, Polygon, shape

from .authored import load_layers, project_local


@dataclass
class Hall:
    entrance: str
    building: str
    origin: tuple[float, float]
    heading: float
    aisle: tuple[float, float]  # approach depth, clear half-width (m)
    opening_m: tuple[float, float]  # clear width and minimum headroom from the landing
    # Each element: finish, eight ENU corners, light intensity. Coordinates relative to the entry floor.
    elements: list = field(default_factory=list)
    obstacles: list = field(default_factory=list)

    def plan(self, right, inward):
        t = math.radians(self.heading)
        c, s = math.cos(t), math.sin(t)
        return self.origin[0]+right*c+inward*s, self.origin[1]-right*s+inward*c

    def block(self, finish, x, d, y, w, length, height, light=0):
        if min(w, length, height) <= 0 or y-height/2 < -1e-6 or y+height/2 > 3.00001:
            raise ValueError(f"invalid dining hall component: {finish}")
        corners = np.array([(*self.plan(x+sx*w, d+sd*length), y+sy*height)
                            for sy in (-.5, .5) for sd in (-.5, .5) for sx in (-.5, .5)])
        self.elements.append((finish, corners, light))

    def solid(self, x, d, w, length, height):
        # Low collision envelopes; all detailed parts remain distinct geometry.
        plan = Polygon([self.plan(x+i*w, d+j*length)
                        for i,j in ((-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5))])
        self.obstacles.append((plan, height))


def table(hall, x, d):
    b = hall.block
    b("honey", x,d,.735, 1.46,.76,.07)
    for side in (-1,1):
        for end in (-1,1):
            b("oak", x+.63*side,d+end*.30,.35, .065,.065,.70)
            u,v = x+.34*side,d+end*.64
            b("oak", u,v,.45, .45,.42,.06)
            for offset in (-.16,.16):
                for leg in (-.16,.16):
                    b("oak", u+offset,v+leg,.21, .045,.045,.42)
            for offset in (-.17,0,.17):
                b("oak", u+offset,v+end*.186,.65, .045,.04,.36)
            b("honey", u,v+end*.186,.85, .46,.06,.08)
    hall.solid(x,d,1.44,1.66,.79)


def service(hall, spec):
    left,right,d = spec["service_front_m"]
    w, centre = right-left, (right+left)/2
    b = hall.block
    b("line", centre,d+.41,.085, w,.76,.17)
    b("counter", centre,d+.40,.51, w,.79,.72)
    b("tile", centre,d+.40,.915, w,.92,.09)
    b("gold", centre,d-.01,.85, w,.044,.024)
    b("trim", centre,d+.44,1.505, w,.045,.056)
    b("trim", centre,d+.44,2.49, w,.34,.90)
    b("ceramic", centre,d+1.39,1.485, w,.08,2.97)
    # Keep the under-glass serving slot open. Only the upper panels are glazed.
    colours = spec["fascia_accents"]
    pitch = w/len(colours)
    for index in range(len(colours)+1):
        b("trim", left+index*pitch,d+.43,1.52, .086,.122,1.12)
    for index,colour in enumerate(colours):
        x = left+(index+.5)*pitch
        b("pane", x,d+.45,1.785, pitch-.09,.012,.51)
        b("panel", x,d+.235,2.265, pitch-.03,.08,.385, 12)
        b(colour, x,d+.235,2.675, pitch-.15,.09,.334, 12)
        # Original bowl-and-steam pictograms; no invented brand, menu or prices.
        for k in range(3):
            b("lamp", x,d+.177,2.604+k*.033, .14+k*.075,.015,.033, 12)
        for off in (-.075,0,.075):
            b("lamp", x+off,d+.177,2.732, .018,.016,.085, 12)
        for off,accent in ((-.66,"rose"),(0,"mint"),(.66,"gold")):
            b(accent, x+off-.17,d+.181,2.27, .162,.016,.165, 12)
            for z,width in ((2.32,.28),(2.24,.22)):
                b("trim", x+off+.095,d+.181,z, width,.016,.026, 12)
        b("trim", x-.64,d+.19,1.07, .25,.11,.22)
        b("mint", x-.64,d+.127,1.09, .208,.022,.12)
        for off in (-.15,.22,.59):
            b("metal", x+off,d+.52,1.00, .34,.36,.08)
            b("slat", x+off,d+.52,1.044, .274,.30,.012)
    hall.solid(centre,d+.40,w,.85,.96)
    hall.solid(centre,d+1.39,w,.08,2.97)


def furnish(spec, entrance, origin, shell):
    props = entrance["properties"]
    door = project_local(shape(entrance["geometry"]),origin)
    hall = Hall(props["id"], props["parent"], (door.x,door.y), spec["inward_grid_deg"],
                tuple(spec["clear_aisle_m"]), tuple(spec["opening_m"]))
    left,start,right,end = spec["ceiling_m"]
    w, length = right-left, end-start
    x,d = (left+right)/2, (start+end)/2
    b = hall.block
    b("tile", x,d,.006, w,length,.012)
    for off in (-1.44,1.44):
        b("line", off,(start+9.68)/2,.016, .068,9.68-start,.008)
    b("line", x,9.74,.016, w,.12,.008)
    b("trim", x,d,2.975, w,length,.05)
    for k in range(round(w/.16)):
        b("slat", left+k*.16+.08,d,2.915, .072,length,.07)
    for a in spec["strip_centres_m"]:
        for row in spec["strip_rows_m"]:
            b("lamp", a,row,2.843, .095,1.46,.072, 14)
    for a,depth in spec["pillar_centres_m"]:
        b("oak", a,depth,1.34, .52,.52,2.68)
        b("line", a,depth,.085, .54,.54,.17)
        b("honey", a,depth,2.715, .80,.80,.07)
        b("tile", a,depth,2.82, 1.24,1.24,.14)
        for off in (-.21,.21):
            b("lamp", a+off,depth-.27,1.42, .023,.022,2.50)
        hall.solid(a,depth,.52,.52,2.68)
    for a,depth in spec["table_centres_m"]:
        table(hall,a,depth)
    service(hall,spec)
    plan = MultiPoint(np.concatenate([p[:,:2] for _,p,_ in hall.elements])).convex_hull
    if not shell.covers(plan):
        raise ValueError(f"{hall.entrance}: dining hall extends outside its building")
    for i,(body,_) in enumerate(hall.obstacles):
        if any(body.intersects(other) for other,_ in hall.obstacles[:i]):
            raise ValueError(f"{hall.entrance}: intersecting furniture")
    return hall


def dining_halls(root, origin):
    authored = json.loads((root/"twin/landscape/dining-halls.json").read_bytes())
    if authored["format"] != "map-dining-halls/1":
        raise ValueError("unknown dining hall format")
    layers = load_layers(root, names=("entrances","buildings"))
    doors = {e["properties"]["id"]:e for e in layers["entrances"]}
    buildings = {e["properties"]["id"]:e for e in layers["buildings"]}
    mats = json.loads((root/"twin/vocabulary/materials.json").read_bytes())
    colours = {k: (v if v.startswith("#") else mats[v]["base_color"])
               for k,v in authored["finishes"].items()}
    halls = []
    for row in authored["halls"]:
        door = doors[row["entrance"]]
        shell = project_local(shape(buildings[door["properties"]["parent"]]["geometry"]), origin)
        halls.append(furnish(row, door, origin, shell))
    return colours, halls

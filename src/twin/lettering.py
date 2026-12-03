"""A few hand-drawn monoline wayfinding glyphs, independent of fonts and source images."""
from shapely.geometry import LineString
from shapely.ops import unary_union

GLYPHS = {
    'L':['08 00 60'], 'I':['08 68','38 30','00 60'],
    'B':['00 08 48 67 65 44 04','44 63 61 40 00'],
    'R':['00 08 48 67 65 44 04','34 60'],
    'A':['00 28 48 60','13 53'],'Y':['08 34 68','34 30'],
    '图':['00 08 68 60 00','26 34 55','25 45 23','23 41','31 40'],
    '书':['06 45 45 43','04 63 61 51','38 30','57 66'],
    '馆':['18 06','17 26 15','14 10 21','48 47','27 67 66','25 55 53 23 21 61 60 20 25'],
}


def write(part, frame, text, u, centre, bottom, height, stroke=.1):
    """Place solid, neutral letters on a vertical facade; the baseline reads from the lawn."""
    scale=height/8
    pitch=8.7*scale
    start=centre + (len(text)-1)*pitch/2 + 3*scale
    for i,c in enumerate(text):
        if c not in GLYPHS:
            raise ValueError(f'no wayfinding glyph for {c!r}')
        ink=unary_union([LineString([(int(k[0])*scale,int(k[1])*scale)
                      for k in path.split()]).buffer(stroke/2,cap_style=2,join_style=2)
                      for path in GLYPHS[c]])
        origin=start-i*pitch
        from shapely import constrained_delaunay_triangles
        for g in getattr(ink,'geoms',[ink]):
            for t in constrained_delaunay_triangles(g).geoms:
                if not g.covers(t.representative_point()):continue
                pts=list(t.exterior.coords)[:3]
                cross=(pts[1][0]-pts[0][0])*(pts[2][1]-pts[0][1])-(pts[1][1]-pts[0][1])*(pts[2][0]-pts[0][0])
                if cross<0:pts.reverse()
                xyz=[(*frame.xy(u,origin-x),bottom+y) for x,y in pts]
                part.tri(*xyz,*pts)

"""Authored local grade: one piecewise-linear surface for meshes, bases and anchors."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import json
import math

import numpy as np
from shapely import STRtree, constrained_delaunay_triangles, delaunay_triangles, get_coordinates, get_parts
from shapely.geometry import LineString, MultiPoint, Point, shape
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points

from .mesh import Part, flat, rings

_EPS = 1e-8
_ATTRIBUTION = ('produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and '
                '© Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS '
                'by the European Union and ESA; all rights reserved')
_NOTICE = ('The organisations in charge of the Copernicus programme by law or by '
           'delegation do not incur any liability for any use of the Copernicus WorldDEM-30')


@dataclass(frozen=True)
class Facet:
    polygon: object
    anchor: tuple[float, float, float]
    east_slope: float
    north_slope: float
    points: tuple

    def height(self, x, y):
        a, b, z = self.anchor
        return z + (x-a)*self.east_slope + (y-b)*self.north_slope


@dataclass(frozen=True)
class Water:
    polygon: object
    height_m: float


class DrapedPart(Part):
    """Interpolate shared grade normals so encoded ground vertices can weld."""
    def __init__(self, material, terrain):
        super().__init__(material)
        self.terrain = terrain

    def arrays(self):
        positions, _, uv, ao = super().arrays()
        normals = np.asarray([self.terrain.normal(x,y) for x,y,_ in positions]).reshape(-1,3)
        return positions,normals,uv,ao


class Terrain:
    """World-space terrain in metres above the campus centroid grade.

    ground() is the land-grade TIN. height() also resolves mapped, horizontal
    water surfaces. Use ground() for foundations and approaches on dry banks.
    """
    def __init__(self, heights=None, origin_m=None, water_m=None):
        self.origin_m = origin_m
        self.water_m = water_m or {}
        self.waters = ()
        self._water_index = STRtree([])
        self.facets = []
        self.active = heights is not None
        if not self.active:
            return
        points = MultiPoint(sorted(heights))
        self.domain = points.convex_hull
        if self.domain.geom_type != 'Polygon':
            raise ValueError('terrain controls must cover a two-dimensional area')
        normals = defaultdict(lambda: np.zeros(3))
        for tri in delaunay_triangles(points).geoms:
            a, b, c = tri.exterior.coords[:3]
            za, zb, zc = (heights[p] for p in (a,b,c))
            u = np.subtract(b,a); v = np.subtract(c,a)
            sx, sy = np.linalg.solve(np.stack((u,v)), [zb-za, zc-za])
            self.facets.append(Facet(tri, (*a, za), sx, sy, (a,b,c)))
            normal = np.array([-sx,-sy,1.])
            normal /= np.linalg.norm(normal)
            for p in (a,b,c):
                normals[p] += normal
        self._normals = {p:n/np.linalg.norm(n) for p,n in normals.items()}
        self._normal_cache = {}
        self._index = STRtree([f.polygon for f in self.facets])
        self._outline = self.domain.boundary

    @classmethod
    def load(cls, path, local):
        if not path.is_file():
            return cls()
        content = json.loads(path.read_bytes())
        if content.get('type') != 'FeatureCollection':
            raise ValueError('terrain layer must be a FeatureCollection')
        points, water, ids, datum = {}, {}, set(), None
        for f in content['features']:
            q = f['properties']
            k, key, z = q['kind'], q['id'], q['height_m']
            xy = local(shape(f['geometry']))
            if key in ids or not isinstance(xy, Point) or not math.isfinite(z):
                raise ValueError(f'invalid terrain control {key}')
            ids.add(key)
            if k == 'water-level':
                which = q['water']
                if which in water:
                    raise ValueError(f'duplicate water level {which}')
                water[which] = (xy,z)
                continue
            key_xy = xy.coords[0]
            if k == 'datum':
                if datum is not None or math.hypot(*key_xy) > .025:
                    raise ValueError('terrain datum must be unique at the campus centroid')
                datum = z
                key_xy = (0.,0.)
            elif k not in ('grade','relief','shore'):
                raise ValueError(f'unknown terrain point kind {k}')
            if key_xy in points:
                raise ValueError('duplicated terrain point')
            points[key_xy] = z
        if datum is None:
            raise ValueError('terrain has no vertical datum')
        return cls({xy:z-datum for xy,z in points.items()}, datum,
                   {k:(p,z-datum) for k,(p,z) in water.items()})

    @property
    def datum(self):
        if self.active:
            return dict(crs='EPSG:3855', origin_m=self.origin_m, reference='campus-centroid-ground',
                        control_resolution_m=30, control_increment_m=.5, attribution=_ATTRIBUTION, notice=_NOTICE)

    def set_water(self, surfaces):
        self.waters = tuple(surfaces)
        self._water_index = STRtree([w.polygon for w in self.waters])

    def facets_on(self, polygon):
        for i in sorted(self._index.query(polygon, predicate='intersects')):
            yield self.facets[i]

    def ground(self, x, y):
        if not self.active:
            return 0.
        p = Point(x,y)
        indices = self._index.query(p, predicate='intersects')
        if len(indices):
            return self.facets[min(indices)].height(x,y)
        # Context props outside the convex hull get the closest supported grade
        # instead of aggressively extrapolating across unsigned terrain.
        nearest = nearest_points(self._outline, p)[0]
        idx = self._index.nearest(nearest)
        return self.facets[idx].height(nearest.x,nearest.y)

    def normal(self, x, y):
        key = round(x,7),round(y,7)
        saved = self._normal_cache.get(key)
        if saved is not None:
            return saved
        pt = Point(x,y)
        # At a clipped boundary the last decimal can be just outside one
        # triangle; a nearest lookup still picks the same shared edge normal.
        i = self._index.nearest(pt)
        a,b,c = self.facets[i].points
        u0,u1 = b[0]-a[0], b[1]-a[1]
        v0,v1 = c[0]-a[0], c[1]-a[1]
        det = u0*v1-u1*v0
        s = ((x-a[0])*v1-(y-a[1])*v0)/det
        t = (u0*(y-a[1])-u1*(x-a[0]))/det
        n = self._normals[a]*(1.-s-t)+self._normals[b]*s+self._normals[c]*t
        n /= np.linalg.norm(n)
        self._normal_cache[key] = n
        return n

    def height(self, x, y):
        p = Point(x,y)
        for i in sorted(self._water_index.query(p, predicate='intersects')):
            if self.waters[i].polygon.contains(p):
                return self.waters[i].height_m
        return self.ground(x,y)

    def grade_range(self, polygon):
        """Exact extrema on a piecewise-linear footprint, not just its corners."""
        values = []
        if self.active:
            for face in self.facets_on(polygon):
                values.extend(face.height(x,y) for x,y in get_coordinates(face.polygon.intersection(polygon)))
            if values:
                return min(values), max(values)
        z = self.ground(*polygon.representative_point().coords[0])
        return z,z

    def edge_points(self, edge):
        """Split a line where the grade slope changes; both sides use the same z."""
        if not self.active:
            return list(edge.coords)
        values = [0., edge.length]
        for facet in self.facets_on(edge):
            for x,y in get_coordinates(edge.intersection(facet.polygon.boundary)):
                values.append(edge.project(Point(x,y)))
        # Preserve exact endpoints against a stored polygon edge; round only
        # split parameters to deduplicate GEOS intersections from both faces.
        inside = sorted({round(t,7) for t in values if 1e-7 < t < edge.length-1e-7})
        return [edge.coords[0], *[edge.interpolate(t).coords[0] for t in inside],
                edge.coords[-1]]

    def drape(self, part, polygon, lift=0., facets=None):
        """Constrain all triangles to the same grade planes, preserving holes."""
        if not self.active:
            flat(part, polygon, lift)
            return
        if not self.domain.covers(polygon):
            raise ValueError('draped geometry outside the authored terrain extent')
        for face in self.facets_on(polygon) if facets is None else facets:
            block = polygon.intersection(face.polygon)
            for piece in get_parts(block):
                if piece.geom_type != 'Polygon' or piece.area < _EPS:
                    continue
                for t in constrained_delaunay_triangles(piece).geoms:
                    if t.area < _EPS:
                        continue
                    coords = orient(t, 1.).exterior.coords[:3]
                    xyz = [(x,y,face.height(x,y)+lift) for x,y in coords]
                    part.tri(*xyz, *coords)

    def foundation(self, part, footprint, base, height=.28):
        """A narrow grade-following plinth, in the building's local height frame."""
        if not self.active:
            return
        _, high = self.grade_range(footprint)
        if high-base < .35:
            return
        skirt = footprint.buffer(.045, join_style=2)
        for poly in get_parts(skirt):
            if poly.geom_type != 'Polygon':
                continue
            for _, ring in rings(poly):
                u = 0.
                for a,b in zip(ring,ring[1:]):
                    for c,d in zip((samples := self.edge_points(LineString([a,b]))), samples[1:]):
                        span = math.dist(c,d)
                        if span < 1e-5:
                            continue
                        g0 = max(0.,self.ground(*c)-base)+height
                        g1 = max(0.,self.ground(*d)-base)+height
                        part.quad((*c,0.), (*d,0.), (*d,g1), (*c,g0),
                                  (u,0.), (u+span,0.), (u+span,g1), (u,g0))
                        u += span
        # Close the thin ledge between the masonry face and the supported wall.
        for cap in get_parts(skirt.difference(footprint)):
            if cap.geom_type == 'Polygon':
                top = Part(part.material)
                self.drape(top,cap,height-base)
                part.positions.extend(top.positions)
                part.uvs.extend(top.uvs)
                part.ao.extend(top.ao)

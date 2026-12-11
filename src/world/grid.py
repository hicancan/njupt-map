"""Raster masks. Geometry is sampled at source cell centres, never pixel corners."""
from dataclasses import dataclass
from math import ceil, floor

import numpy as np
from shapely import contains_xy


@dataclass(frozen=True)
class Grid:
    x0: int
    z0: int
    width: int
    height: int

    @classmethod
    def around(cls, campus, margin=40):
        west, south, east, north = campus.bounds
        x0, z0 = floor(west) - margin, floor(south) - margin
        return cls(x0, z0, ceil(east) + margin - x0, ceil(north) + margin - z0)

    @property
    def shape(self):
        return self.height, self.width

    @property
    def xs(self):
        return self.x0 + np.arange(self.width) + 0.5

    @property
    def zs(self):
        return self.z0 + np.arange(self.height) + 0.5

    def mask(self, geom):
        result = np.zeros(self.shape, dtype=bool)
        if geom.is_empty:
            return result
        west, south, east, north = geom.bounds
        i0, i1 = max(0, floor(west) - self.x0), min(self.width, ceil(east) - self.x0)
        j0, j1 = max(0, floor(south) - self.z0), min(self.height, ceil(north) - self.z0)
        if i0 < i1 and j0 < j1:
            x = np.arange(i0, i1) + self.x0 + 0.5
            z = np.arange(j0, j1) + self.z0 + 0.5
            result[j0:j1, i0:i1] = contains_xy(geom, x[None, :], z[:, None])
        return result

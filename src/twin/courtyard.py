"""Courtyard floor rings and beds share their patches with landscaping."""
from shapely import union_all

from .planting import court_polygons


def courtyard_surfaces(courtyards, rules):
    """Like other ground authoring, return (material, patch, height) for tiling."""
    layers = rules['layers']
    for _, geom, profile in courtyards:
        whole = union_all(list(court_polygons(geom, {'inset_m': 0., 'min_area_m2': 1.})))
        beds = union_all(list(court_polygons(geom, profile)))
        paving = whole.difference(beds)
        # Above the broad campus landcover, but close to grade for arcades/stairs.
        for material, geom in ((layers['surfaces'], paving), (layers['greens'], beds)):
            if not geom.is_empty:
                yield material, geom, .15

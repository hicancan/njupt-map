"""Published author grid, projection and known datum; no network or raw DSM required."""
import hashlib
import json
from pathlib import Path

import numpy as np
from src.map.authored import load_layers, origin_of

ROOT=Path(__file__).resolve().parents[1]


def test_region_grid_and_extent():
    folder=ROOT/'map'/'terrain-region'
    spec=json.loads((folder/'index.json').read_bytes())
    raw=(folder/spec['grid_file']).read_bytes()
    assert spec['format']=='regional-heightfield/1'
    assert hashlib.sha256(raw).hexdigest()==spec['sha256']
    assert len(raw)==2*np.prod(spec['size'])
    heights=np.frombuffer(raw,dtype='<i2').reshape(spec['size'])*spec['unit_m']
    assert np.isfinite(heights).all()
    assert spec['projected_origin_m']==origin_of(load_layers(ROOT))
    assert spec['horizontal_crs']=='EPSG:32650' and spec['vertical_crs']=='EPSG:3855'
    levels=json.loads((ROOT/'map/layers/terrain.geojson').read_bytes())['features']
    origin,=[f['properties'] for f in levels if f['properties']['kind']=='datum']
    assert spec['vertical_origin_m']==origin['height_m']
    assert spec['source']['sha256']==json.loads((ROOT/'bindings/terrain/source.json').read_bytes())['sha256']
    assert spec['source']['attribution'] and spec['source']['notice']
    assert heights.max()-heights.min()>200
    diameter=spec['step_m']*(spec['size'][0]-1)
    assert diameter==12288
    assert len(set(d['step_m'] for d in spec['lod']))>=3

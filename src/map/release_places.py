"""Export the canonical place index bound to one immutable world package."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
import tarfile

import zstandard

ROOT = Path(__file__).resolve().parents[2]
PLACES_LAYER = 'map/layers/places.geojson'
PLACES_FILENAME = 'places.json'
PLACES_FORMAT = 'njupt-world-places/1'
WORLD_PACK = 'world.pack'
WORLD_FORMAT = 'luanti-world-pack/1'
CAMPUS_HEADER = 'luanti/games/njupt/mods/campus/campus.json'


def source_revision(root: Path) -> str:
    pin = subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=root, check=True,
                         capture_output=True, text=True).stdout.strip()
    committed = subprocess.run(['git', 'show', f'{pin}:{PLACES_LAYER}'], cwd=root, check=True,
                               capture_output=True).stdout
    if json.loads(committed) != json.loads((root / PLACES_LAYER).read_bytes()):
        raise ValueError(f'{PLACES_LAYER} differs from source commit {pin}')
    return pin


def packed_grid(world_pack: bytes) -> dict:
    header = None
    with zstandard.ZstdDecompressor().stream_reader(BytesIO(world_pack)) as decoded:
        with tarfile.open(fileobj=decoded, mode='r|') as archive:
            for member in archive:
                if member.name != CAMPUS_HEADER:
                    continue
                if header is not None or not member.isfile() or not 0 < member.size <= 1_048_576:
                    raise ValueError('invalid or duplicate campus.json in world.pack')
                header = json.load(archive.extractfile(member))
    if (not isinstance(header, dict) or header.get('format') != 'njupt-campus-columns'
            or header.get('version') != 1 or header.get('crs') != 'EPSG:32650'):
        raise ValueError('missing or unsupported campus grid in world.pack')
    origin, datum = header.get('origin_easting_northing'), header.get('datum_height_m')
    if not isinstance(origin, list) or len(origin) != 2 or any(
            type(v) not in (int, float) or not math.isfinite(v) for v in (*origin, datum)):
        raise ValueError('invalid campus grid origin or height datum')
    if (any(type(header.get(key)) is not int for key in ('x0', 'z0', 'w', 'h'))
            or min(header['w'], header['h']) < 1):
        raise ValueError('invalid campus grid bounds')
    return {**{key: header[key] for key in ('crs', 'origin_easting_northing', 'datum_height_m', 'x0', 'z0', 'w', 'h')},
            'cell_size_m': 1, 'axes': {'+x': 'east', '+z': 'north', '+y': 'up'},
            'point_to_cell': {'project_from': 'EPSG:4326',
                              'x': 'floor(easting - origin_easting_northing[0])',
                              'z': 'floor(northing - origin_easting_northing[1])',
                              'bounds': 'x0 <= x < x0 + w and z0 <= z < z0 + h'}}


def export_places(root: Path, version: str, source_commit: str, world_pack: bytes) -> bytes:
    """Return deterministic GeoJSON without inventing a reachable voxel coordinate."""
    if not re.fullmatch(r'(?:map-v|world-v)[0-9]+\.[0-9]+\.[0-9]+', version):
        raise ValueError('expected a release version map-vX.Y.Z or world-vX.Y.Z')
    if not re.fullmatch(r'[0-9a-f]{40}', source_commit):
        raise ValueError('expected a full source commit SHA-1')
    source = json.loads((root / PLACES_LAYER).read_bytes())
    if source.get('type') != 'FeatureCollection' or not isinstance(source.get('features'), list):
        raise ValueError('places source is not a GeoJSON FeatureCollection')
    ids = set()
    for feature in source['features']:
        properties = feature.get('properties') or {}
        ident = properties.get('id')
        if not isinstance(ident, str) or not ident or ident in ids:
            raise ValueError(f'missing or duplicate authored place ID: {ident!r}')
        ids.add(ident)
        geometry = feature.get('geometry') or {}
        xy = geometry.get('coordinates')
        if (feature.get('type') != 'Feature' or geometry.get('type') != 'Point'
                or not isinstance(xy, list) or len(xy) != 2
                or any(type(value) not in (int, float) or not -limit <= value <= limit
                       for value, limit in zip(xy, (180, 90)))):
            raise ValueError(f'expected authored WGS84 Point for {ident!r}')
    data = {
        **source, 'format': PLACES_FORMAT, 'version': version, 'source_commit': source_commit,
        'source_layer': PLACES_LAYER,
        'coordinates': {'crs': 'EPSG:4326', 'axis_order': ['longitude', 'latitude'], 'units': 'degrees',
                        'semantics': 'authored-reference-not-navigation'},
        'world': {'pack': WORLD_PACK, 'format': WORLD_FORMAT,
                  'bytes': len(world_pack), 'sha256': sha256(world_pack).hexdigest(), 'grid': packed_grid(world_pack)},
    }
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='authored njupt-map source checkout')
    parser.add_argument('--version', required=True, help='immutable map-vX.Y.Z or world-vX.Y.Z release tag')
    parser.add_argument('--pack', required=True, type=Path, help='world.pack paired with this index')
    parser.add_argument('--output', required=True, type=Path, help='path to write places.json')
    args = parser.parse_args(argv)
    data = export_places(args.root, args.version, source_revision(args.root), args.pack.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(f'{args.output}: {len(data)} bytes; sha256:{sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()

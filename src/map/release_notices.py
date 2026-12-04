"""Check downstream map notices against the two authored rights records; no network or observation inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def release_notices(root: Path, layout: dict) -> dict:
    """Fail closed before staging, including when the produced manifest dropped an author notice."""
    author = json.loads((root / 'map/terrain-region/index.json').read_bytes())
    datum = json.loads((root / 'twin/landscape/vertical-datum.json').read_bytes())
    actual = layout.get('regional_terrain') or {}

    def checked(section, keys):
        result = {}
        for key in keys:
            expected = author[section].get(key)
            if (not isinstance(expected, str) or not expected.strip()
                    or (actual.get(section) or {}).get(key) != expected):
                raise ValueError(f'missing or altered regional release notice: {section}.{key}')
            result[key] = expected
        return result

    dem = checked('source', ('product', 'attribution', 'notice', 'license', 'collection', 'doi'))
    osm = checked('visibility', ('osm_attribution', 'osm_copyright', 'osm_license'))
    for key in ('attribution', 'notice'):
        if (datum.get(key) != dem[key] or (layout.get('vertical_datum') or {}).get(key) != dem[key]):
            raise ValueError(f'missing or altered vertical-datum release notice: {key}')
    return {'elevation': dem, 'osm_spatial_data': {
        'attribution': osm['osm_attribution'], 'copyright': osm['osm_copyright'],
        'license': osm['osm_license'], 'derived_data_in_release_archive': 'map/layers/'}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('twin_manifest', type=Path, help='the actual production or staged twin manifest')
    parser.add_argument('--release-manifest', type=Path, help='also compare enclosing map release notices')
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    notices = release_notices(args.root, json.loads(args.twin_manifest.read_bytes()))
    if args.release_manifest and json.loads(args.release_manifest.read_bytes()).get('source_notices') != notices:
        parser.error('outer release source_notices is missing or different')
    print(json.dumps(notices, ensure_ascii=False, indent=2))

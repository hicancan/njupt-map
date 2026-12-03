"""Measure the published college masks against the isolated full-resolution pack."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.twin.compare import measure, packed_silhouette, reference_masks


def scores(pack):
    camera_root = ROOT / 'bindings' / 'cameras'
    regions = json.loads((HERE / 'college-group-regions.json').read_bytes())
    group = json.loads((camera_root / (regions['camera'] + '.json')).read_bytes())
    materials = json.loads((camera_root / 'campus' / 'BV1934y1g7zT-144.json').read_bytes())
    cases = {'materials_144': materials, 'electronics_2358': group}
    for name, region in regions['regions'].items():
        cases[name + '_2358'] = {**group, 'silhouette': region}
    return {name: measure(packed_silhouette(camera, pack), *reference_masks(camera))
            for name, camera in cases.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack-dir', type=Path, required=True)
    print(json.dumps(scores(parser.parse_args().pack_dir), indent=2, allow_nan=False))

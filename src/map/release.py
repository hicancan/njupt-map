from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]

# Keep the direct path invocation used by older workflow checkouts working.
if not __package__:
    sys.path.insert(0, str(ROOT))
from src.map.release_assets import stage_release
from src.map.release_mtg import release_mtg


def main(argv=None):
    parser = argparse.ArgumentParser(description='Build, verify, package and publish one immutable authored-map release.')
    parser.add_argument('version', nargs='?', default='map-v0.2.0', help='map-vX.Y.Z (default: map-v0.2.0)')
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'release')
    parser.add_argument('--dry-run', action='store_true', help='build and package without calling gh release create')
    args = parser.parse_args(argv)
    version = args.version if args.version.startswith('map-v') else 'map-v' + args.version
    for module, options in (('src.map.format_geojson', ['--check']), ('src.map.build_authored', []), ('src.twin', [])):
        subprocess.run([sys.executable, '-m', module, *options], cwd=ROOT, check=True)
    with release_mtg(ROOT) as mtg:
        subprocess.run([sys.executable, '-m', 'src.world', '--mtg', str(mtg)], cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-m', 'src.world.audit', '--pack', 'build/world/world.pack',
                    '--output', 'build/world/audit'], cwd=ROOT, check=True)
    assets = stage_release(ROOT, args.output, version)
    if not args.dry_run:
        subprocess.run(['gh', 'release', 'create', version, str(assets.archive), str(assets.manifest),
                        str(assets.twin_manifest), str(assets.twin_pack), str(assets.world_pack), str(assets.places),
                        '--title', version,
                        '--notes', 'Authored NJUPT campus map', '--latest'], cwd=ROOT, check=True)
    print(json.dumps({'version': version, 'archive': str(assets.archive), 'manifest': str(assets.manifest),
                      'twin_manifest': str(assets.twin_manifest), 'twin_pack': str(assets.twin_pack),
                      'world_pack': str(assets.world_pack), 'places': str(assets.places),
                      'published': not args.dry_run}, ensure_ascii=False))


if __name__ == '__main__':
    main()

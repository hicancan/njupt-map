"""Verify independent runs of a single Web build; never splice observations."""
import argparse
from pathlib import Path
import json
import sys
import shutil

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from src.world.release_walk import ROUTES, check, digest, seal

PINS = (
    'pack_sha256', 'source_commit', 'wasm_sha256', 'engine', 'bridge_sha256',
    'runtime_sha256', 'launcher_sha256', 'viewport', 'viewing_range',
    'runner_sha256', 'validator_sha256', 'observer_sha256', 'routes_sha256', 'schema',
)


def join(inputs, pack, source, site, out):
    dst = Path(out)
    dst.mkdir(parents=True, exist_ok=False)
    plan = root / 'world/five-route-policy.json'
    stage = site / 'world'
    release = json.loads((stage / 'release.json').read_bytes())
    engine = stage / 'assets' / release['engine']
    sha = lambda f: digest(f.read_bytes())
    here = Path(__file__).resolve().parent
    common = dict(
        schema='world-walk/v1', source_commit=source, pack_sha256=sha(pack),
        wasm_sha256=sha(engine/'luanti.wasm'), engine=release['engine'],
        bridge_sha256=sha(stage/'assets'/release['bridge']/'bridge.pack'),
        runtime_sha256=sha(stage/'runtime.js'), launcher_sha256=sha(engine/'launcher.js'),
        viewport=[480,270], viewing_range=24, runner_sha256=sha(here/'walk.py'),
        validator_sha256=sha(root/'src/world/release_walk.py'),
        observer_sha256=sha(here/'observe.lua'), routes_sha256=sha(here/'routes.json'),
    )
    check(release['world'] == common['pack_sha256']
          and release['bridge'] == common['bridge_sha256'], 'asset pin mismatch')
    check(set(PINS) == set(common), 'unexpected or missing shared pin')
    routes = {}
    for receipt in inputs:
        run = json.loads(receipt.read_bytes())
        for pin in PINS:
            check(run.get(pin) == common[pin], f'{receipt.name}: mismatched {pin}')
        for key, record in run['routes'].items():
            if record.get('reason') == 'not_run':
                continue
            check(key in ROUTES and key not in routes, f'{key}: unexpected or duplicate')
            check(record['status'] == 'PASS' and record['reason'] == 'reached'
                  and not record.get('errors') and not record.get('observed_gap_violation')
                  and record['prefix_verified'] and record['max_gap_m'] <= 2,
                  f'{key}: invalid or incomplete run')
            directory = dst / key
            directory.mkdir()
            for entry in [record['trace'], record['raf'], record['pulse_log'], record['client'],
                          *record['shots']]:
                name = entry['path']
                check(Path(name).name == name and '\\' not in name
                      and (name.startswith(key+'-') or name == key+'.jsonl'), 'invalid input path')
                path = receipt.parent / name
                check(not path.is_symlink() and sha(path) == entry['sha256'], 'bad artifact')
                shutil.copyfile(path, directory / name)
                entry['path'] = f'{key}/{name}'
            routes[key] = record
    check(set(routes) == set(ROUTES), 'all five runs are required')
    proof = dst / 'gate.json'
    proof.write_text(json.dumps({**common, 'pass': True, 'routes': routes},
                                ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return seal(pack, proof, source, dst / 'walk-evidence.zip', plan)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pack', type=Path, required=True)
    p.add_argument('--site', type=Path, required=True)
    p.add_argument('--source', required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('receipts', type=Path, nargs='+')
    a = p.parse_args()
    print(json.dumps(join(a.receipts, a.pack, a.source, a.site, a.out)))

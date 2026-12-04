"""Check reported central-axis material transitions on the actual native walk runtime.

The short diagnostic lines isolate failures; the exact, unmodified public route
is independently required. No respawn, skipped node, looser body or teleport.
Input data come from the *same* map revision as the pack. Use the native runner
built from bindings/terrain/axis-qa/walk-replay.rs, not a projection-only tool.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from math import hypot
from pathlib import Path
import subprocess
import sys

# A small distance either side of a recorded blocker, along the route direction.
# These locations are regression witnesses, never tests in the product code.
WITNESSES = {
    'inlaid-stone': ([58.9671465, -827.0988242], [1., 0.], .5),
    'old-walkway-margin': ([66.0880048, -826.9961926], [1., .01440], .5),
    'road-plaza-margin': ([67.4911314, -777.9592060], [-.0192001, .9998157], .5),
}


def probe(runner, pack, site, route):
    args = [str(runner.resolve()), str(pack.resolve()), str(site.resolve())]
    def run(rest):
        return json.loads(subprocess.check_output([*args,*rest],text=True))
    def line(spec):
        (x,y), (dx,dy), length = spec
        scale = length/hypot(dx,dy)
        return [[x-s*scale*dx,y-s*scale*dy] for s in (1,-1)]
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    manifest=pack/'manifest.json'
    result = {
        'input_sha256': {'manifest':digest(manifest),'pack':digest(pack/json.loads(manifest.read_bytes())['pack']),
                         'route':digest(route),**{n:digest(site/n) for n in ('entities.json','model.json','network.json')}},
        'crossings': {name:run(['--line',json.dumps(line(spec))]) for name,spec in WITNESSES.items()},
        'unmodified_route':run([str(route.resolve())]),
    }
    def arrived(r):
        phase = r.get('phase')
        status = phase.get('phase') if isinstance(phase,dict) else phase
        return status=='arrived' and r.get('terminal_xy_error_m',float('inf')) < .2
    result['pass']=all(arrived(r) for r in [result['unmodified_route'],*result['crossings'].values()])
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('runner','pack','site','route'):
        ap.add_argument(name,type=Path)
    result=probe(**vars(ap.parse_args()))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    sys.exit(0 if result['pass'] else 1)

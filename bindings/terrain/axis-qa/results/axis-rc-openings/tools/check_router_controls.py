"""Supplementary blind-source synthetic reconnection controls, never a campus replay."""

from collections import defaultdict
import json
import math
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, box

from src.map.passage_routes import reconcile, Structure, Opening


def graph(a,b):
    return {'nodes':[list(a),list(b)], 'edges':[[0,1,math.dist(a,b),19,7]],
            'shapes':[[list(a),list(b)]], 'targets':{'from':[0], 'to':[1]},
            'entrances':{}, 'stats':{}}


def connected(graph, origin, target):
    near=defaultdict(set)
    for a,b,*_ in graph['edges']:
        near[a].add(b)
        near[b].add(a)
    seen=set()
    pending=set(graph['targets'][origin])
    targets=set(graph['targets'][target])
    while pending:
        a=pending.pop()
        if a in targets:
            return True
        seen.add(a)
        pending.update(near[a]-seen)
    return False


def run():
    rots=(0., 17., 79., 159., 272.)
    id_xy=lambda *x:x
    evidence=[]
    for angle in rots:
        transform=lambda g:rotate(g,angle,origin=(0.,0.))
        invert=lambda g:rotate(g,-angle,origin=(0.,0.))
        shell=transform(box(0., -5., 2., 5.))
        outside=transform(LineString(((-3., .0),(5., .0))))
        old=graph(*outside.coords)
        configs=(('clear off-centre', (Opening('real', transform(box(-1, 2, 3, 3.2)), 0.),), (), True),
                 ('no opening declared', (), (), False),
                 ('visual 3cm seam also too narrow if declared',
                      (Opening('slit', transform(box(-1, -.015, 3, .015)), 0.),), (), False),
                 ('0.46m aperture < body diameter',
                      (Opening('narrow', transform(box(-1,-.23,3,.23)), 0.),), (), False),
                 ('one mouth, blind recess',
                      (Opening('blind', transform(box(-1,-.5,1.6,.5)), 0.),), (), False),
                 ('valid shape at wrong story datum',
                      (Opening('upstairs', transform(box(-1, -.7, 3,.7)), 2.8),), (), False),
                 ('separate solid occupies the otherwise open offset aperture',
                      (Opening('real', transform(box(-1, 2, 3, 3.2)), 0.),),
                      (Structure('separate',transform(box(.4,2.,1.4,3.2))),), False),
                 ('terrain discontinuity along path, not at representative points',
                      (Opening('real', transform(box(-1, 2, 3, 3.2)), 0.),), (), False))
        for label, openings, others, expectation in configs:
            def terrain(x,y):
                (u,_),=invert(Point(x,y)).coords
                return None if label.startswith('terrain disc') and .2 < u < .45 else 0.
            candidate, report=reconcile(old, (Structure('portico',shell, openings), *others),
                                        project=id_xy, unproject=id_xy, support_at=terrain)
            actual=connected(candidate,'from','to')
            reverse=connected(candidate,'to','from')
            passed=actual==expectation and reverse==expectation
            opening_clearance=None
            if expectation and actual:
                traced=LineString(candidate['shapes'][0]); permitted=openings[0].polygon
                opening_clearance=traced.distance(shell.difference(permitted))
                assert list(traced.coords[0])==old['nodes'][0] and list(traced.coords[-1])==old['nodes'][1]
                passed &= opening_clearance>.24 and all(
                    math.isclose(candidate['edges'][i][2],LineString(s).length,abs_tol=.00051)
                    for i,s in enumerate(candidate['shapes']))
                passed &= report['diverted'][0]['openings']==['real']
            evidence.append({'control':label,'rotation_deg':angle,'reachable':actual,'reverse':reverse,
                             'expected_reachable':expectation,'clearance_m':opening_clearance,
                             'audit':report,'pass':passed})
    return {'cases':evidence,'passed':sum(r['pass'] for r in evidence), 'all':len(evidence)}


if __name__=='__main__':
    r=run(); print(json.dumps(r,indent=2))
    raise SystemExit(r['passed']!=r['all'])

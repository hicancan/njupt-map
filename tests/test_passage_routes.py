from math import isclose

from shapely.geometry import LineString, Point, box

from src.map.passage_routes import BODY_RADIUS_M, Opening, Structure, reconcile


def identity(x, y):
    return x, y


def graph(points, pairs):
    return {
        'nodes': [list(p) for p in points],
        'edges': [[a, b, Point(points[a]).distance(Point(points[b])), 19, 0] for a, b in pairs],
        'shapes': [[list(points[a]), list(points[b])] for a, b in pairs],
        'names': ['Author road'], 'targets': {'west': [0], 'east': [1]},
        'entrances': {}, 'stats': {'nodes': len(points), 'edges': len(pairs), 'connector_edges': 0},
    }


def route(outdoor, *structures, support=None):
    return reconcile(outdoor, structures, project=identity, unproject=identity, support_at=support)


def test_passes_nearest_opening_and_keeps_original_graph_identity():
    outline = box(0., 0., 4., 8.)
    near = Opening('near', box(-.1, 2., 4.1, 3.5), 2.)
    far = Opening('far', box(-.1, 6., 4.1, 7.5), 2.)
    old = graph([(-3., 1.), (7., 1.), (-9., 1.)], [(0, 1), (2, 0)])
    result, audit = route(old, Structure('portico', outline, (far, near)), support=lambda *_: 2.)
    passage = LineString(result['shapes'][0])
    assert passage.distance(Point(2, 2.75)) < 1.e-6
    assert passage.distance(outline.difference(near.polygon)) >= BODY_RADIUS_M
    assert result['edges'][0][3:] == old['edges'][0][3:]
    assert isclose(result['edges'][0][2], passage.length, abs_tol=.001)
    assert result['shapes'][1] == old['shapes'][1]
    assert result['targets'] == old['targets']
    assert audit['diverted'][0]['openings'] == ['near']
    assert old['shapes'][0] == [[-3., 1.], [7., 1.]]


def test_no_through_connection_if_unrecorded_too_narrow_not_at_grade_or_blind():
    outline = box(0., 0., 4., 8.)
    old = graph([(-3., 1.), (7., 1.)], [(0, 1)])
    invalid = ((), (Opening('too narrow', box(-1, .8, 5, 1.23), 0.),),
               (Opening('different storey', box(-1, .1, 5, 2.), 3.),),
               (Opening('blind room', box(-1, .1, 3., 2.), 0.),))
    for openings in invalid:
        result, audit = route(old, Structure('wall', outline, openings), support=lambda *_: 0.)
        assert len(result['edges']) == 2
        assert result['edges'][0][1] != result['edges'][1][1]
        assert all(not LineString(s).intersects(outline) for s in result['shapes'])
        assert audit['blocked'] == [{'edge': 0, 'structures': ['wall']}]


def test_shared_junction_inside_roof_moves_once_and_remains_connected():
    outline = box(0, 0, 4, 8)
    clear = box(-.1, 3., 4.1, 5.)
    old = graph([(-4., 2.), (8., 2.), (2., 2.), (8., 5.)], [(0, 2), (2, 1), (2, 3)])
    result, audit = route(old, Structure('roof', outline, (Opening('middle', clear, 0.),)))
    assert result['nodes'][2] == [2., 4.]
    assert [e[:2] for e in result['edges']] == [[0, 2], [2, 1], [2, 3]]
    assert result['shapes'][0][-1] == result['shapes'][1][0] == result['shapes'][2][0]
    assert all(LineString(s).distance(outline.difference(clear)) >= BODY_RADIUS_M
               for s in result['shapes'])
    assert len(audit['diverted']) == 3


def test_multiple_footprints_use_legal_apertures_in_path_order():
    a = Structure('r2', box(6, 0, 8, 6), (Opening('right', box(5.9, 3, 8.1, 5), 0.),))
    b = Structure('r1', box(0, 0, 2, 6), (Opening('left', box(-.1, 1, 2.1, 3), 0.),))
    old = graph([(-3., .5), (11., .5)], [(0, 1)])
    result, audit = route(old, a, b)
    line = LineString(result['shapes'][0])
    assert line.project(Point(1, 2)) < line.project(Point(7, 4))
    assert line.distance(a.footprint.difference(a.openings[0].polygon)) >= BODY_RADIUS_M
    assert line.distance(b.footprint.difference(b.openings[0].polygon)) >= BODY_RADIUS_M
    assert audit['diverted'][0]['openings'] == ['left', 'right']


def test_changing_declaration_order_does_not_change_wire_geometry():
    p = box(0, 0, 2, 10)
    a = Opening('a', box(-.1, 1, 2.1, 3), 0.)
    b = Opening('b', box(-.1, 7, 2.1, 9), 0.)
    old = graph([(-3., 5.), (6., 5.)], [(0, 1)])
    assert route(old, Structure('gate', p, (a, b))) == route(old, Structure('gate', p, (b, a)))


def test_close_unverified_side_but_keep_approach_from_existing_opening():
    p = box(0, 0, 8, 12)
    opening = Opening('cross', box(-.1, 2, 8.1, 4), 0.)
    old = graph([(-3., 3.), (11., 3.), (4., 3.), (4., 8.)], [(0, 2), (2, 1), (2, 3)])
    old['entrances']['not_a_through_opening'] = 3
    result, audit = route(old, Structure('portico', p, (opening,)))
    assert audit['blocked'] == [{'edge': 2, 'structures': ['portico']}]
    assert result['entrances']['not_a_through_opening'] != 3
    rebound = audit['target_approaches'][0]
    assert rebound['old_node'] == 3
    assert result['nodes'][rebound['approach_node']][1] < 4. - BODY_RADIUS_M
    assert all(3 not in e[:2] for e in result['edges'])


def test_authorized_passage_works_for_rotated_rounded_model_coordinates():
    from shapely.affinity import rotate, translate
    from shapely.ops import transform

    transform_xy = lambda g: translate(rotate(g, 79., origin=(0, 0)), 681700., 3554130.)
    p = transform_xy(box(0, 0, 4, 10))
    # Independent model digitization left the aperture 6 mm inside each mouth.
    o = transform_xy(box(.006, 4.1, 3.994, 5.4))
    p = transform(lambda x, y: (round(x, 5), round(y, 5)), p)
    o = transform(lambda x, y: (round(x, 5), round(y, 5)), o)
    points = [transform_xy(Point(q)).coords[0] for q in [(-3., 1.), (8., 1.)]]
    result, audit = route(graph(points, [(0, 1)]), Structure('site', p, (Opening('mouth', o, 0.),)))
    assert len(result['edges']) == 1
    assert audit['diverted'][0]['openings'] == ['mouth']


def test_registry_references_canonical_structure_without_copying_envelope(tmp_path):
    import json
    import pytest
    from shapely.geometry import mapping

    from src.map.passage_routes import load_structures
    registry = tmp_path/'structure_openings.geojson'
    source = [{'geometry': mapping(box(0, 0, 4, 8)), 'properties': {'id': 'shell'}},
              {'geometry': mapping(box(8, 0, 10, 4)), 'properties': {'id': 'solid', 'routing_footprint': True}}]
    props = {'id': 'lobby', 'footprint': 'shell', 'role': 'through', 'ground': {'min_m': 1., 'max_m': 1.2}}
    item = {'type': 'Feature', 'geometry': mapping(box(-.1, 1, 4.1, 3)), 'properties': props}

    def write(item):
        registry.write_text(json.dumps({'type': 'FeatureCollection', 'features': [item]}))

    write(item)
    shell, closed = load_structures(registry, source, identity)
    assert shell.footprint.equals(box(0, 0, 4, 8))
    assert shell.openings[0].supports(1.16)
    assert closed.openings == ()
    props['footprint'] = 'missing'
    write(item)
    with pytest.raises(ValueError, match='malformed'):
        load_structures(registry, source, identity)


def test_entrance_role_cannot_offer_a_second_mouth_as_a_shortcut():
    p = box(0, 0, 4, 8)
    old = graph([(-3., 2.), (7., 2.)], [(0, 1)])
    r, audit = route(old, Structure('hall', p, (Opening('entry', box(-1, 1, 5, 3), 0., 0., 'entrance'),)))
    assert len(r['edges']) == 2
    assert not audit['diverted']

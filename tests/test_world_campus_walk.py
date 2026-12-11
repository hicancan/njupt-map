from src.world.review.campus_walk import exterior_stop, nearest, outdoor_walk
from src.world.review.play_campus_walk import overlay, replay_inputs


def test_pick_walkable_ground_edges_and_preserve_goal_node():
    graph = {
        "format": "wayfind-graph/2", "flags": {"walk": 1, "public": 16},
        "nodes": [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 1]],
        "edges": [[0, 1, 6, 3], [1, 2, 7, 3], [0, 2, 2, 2], [0, 3, 1, 17], [3, 2, 1, 17]],
    }
    adjacency = outdoor_walk(graph)
    assert nearest(adjacency, {0}, {2}) == (13, 0, 2, [(0, 1, 0), (1, 2, 1)])
    assert nearest(adjacency, {2}, {1}) == (7, 2, 1, [(2, 1, 1)])
    assert exterior_stop({"targets": {"hall": [2]}}, adjacency, "hall", 1)
    assert not exterior_stop({"targets": {"hall": [2]}}, adjacency, "hall", 0)


def test_held_w_replay_waypoints_keep_all_named_endpoints_without_duplicate_boundary():
    report = {"spawn_xz": [5.5, 5.5], "legs": [
        {"to": "行政楼", "route_xz": [[5.5, 5.5], [5.5, 15.5]]},
        {"to": "教1", "route_xz": [[5.5, 15.5], [10.5, 15.5]]},
    ]}
    pts, stops = replay_inputs(report)
    assert pts == [[5, 5], [5, 15], [10, 15]]
    assert stops == [{"name": "行政楼", "point_index": 2}, {"name": "教1", "point_index": 3}]


def test_route_overlay_preserves_lua_angular_wrap():
    import io
    import tarfile
    import zstandard

    raw = zstandard.ZstdDecompressor().decompress(overlay([[49, -811], [49, -700]]))
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        text = tf.extractfile("luanti/worlds/njupt/worldmods/campus_walk_probe/init.lua").read()
    assert b"[==[[[49,-811],[49,-700]]]==]" in text
    assert b"%(2*math.pi)" in text
    assert b"set_pos" not in text

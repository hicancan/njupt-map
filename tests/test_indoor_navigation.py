from copy import deepcopy
from hashlib import sha256
import json
import unittest

from src.map.build_authored import OUT
from src.map.indoor_nav import outdoor_digest


class IndoorNavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = json.loads((OUT / 'network.json').read_bytes())
        cls.entities = {item['id']: item for item in json.loads((OUT / 'entities.json').read_bytes())}
        cls.checks = json.loads((OUT / 'checks.json').read_bytes())

    def test_room_entities_route_to_buildings_but_modeled_rooms_keep_indoor_targets(self):
        graph = self.graph
        self.assertEqual(graph['format'], 'wayfind-graph/2')
        rooms = set(graph['room_targets'])
        self.assertTrue(rooms)
        self.assertTrue(self.checks['indoor_routing']['passed'])
        self.assertEqual(self.checks['indoor_routing']['reachable_rooms'], len(rooms))
        for leaf in ('教1', '教2', '教3', '教4'):
            self.assertTrue(any(r.startswith(f'仙林/{leaf}-') for r in rooms), leaf)
        outdoor_targets = set()
        for item in self.entities.values():
            if item['kind'] != 'room':
                continue
            floor = self.entities[item['parent']]
            building_id = floor['parent']
            self.assertEqual(self.entities[building_id]['kind'], 'building')
            self.assertEqual(item['routing']['id'], building_id)
            target_nodes = graph['targets'][building_id]
            self.assertTrue(target_nodes)
            self.assertTrue(all(graph['nodes'][n][2] == 0 for n in target_nodes))
            outdoor_targets.update(target_nodes)
        for rid in rooms:
            self.assertEqual(self.entities[rid]['kind'], 'room')
            self.assertTrue(outdoor_targets.isdisjoint(graph['targets'][rid]))
            for n in graph['targets'][rid]:
                coord = graph['nodes'][n]
                self.assertNotEqual(coord[2], 0)
                self.assertEqual(f'{coord[4]}/{coord[2]}', self.entities[rid]['parent'])
        self.assertNotIn('仙林/图书馆-201', rooms)
        self.assertEqual(self.entities['仙林/图书馆-201']['routing']['id'], '仙林/图书馆')

    def test_every_room_door_reaches_campus_and_floor_changes_use_cores(self):
        graph = self.graph
        nodes = graph['nodes']
        walk = [[] for _ in nodes]
        for a, b, _, flags, _, kind in graph['edges']:
            if nodes[a][2] != nodes[b][2]:
                if min(abs(nodes[a][2]), abs(nodes[b][2])):
                    self.assertIn(kind, ('stairs', 'lift'))
                    self.assertEqual(nodes[a][4], nodes[b][4])
                else:
                    self.assertEqual(kind, 'door')
                    self.assertAlmostEqual(nodes[a][3], nodes[b][3], places=3)
            if flags & graph['flags']['walk']:
                walk[a].append(b)
                walk[b].append(a)
        seen, pending = {0}, [0]
        while pending:
            for next_node in walk[pending.pop()]:
                if next_node not in seen:
                    seen.add(next_node)
                    pending.append(next_node)
        self.assertTrue(all(n in seen for room in graph['room_targets'] for n in graph['targets'][room]))

    def test_labels_are_display_only_and_use_common_names(self):
        labels = self.graph['labels']
        self.assertEqual(labels.keys(), self.graph['targets'].keys())
        self.assertEqual(labels['仙林/教1-102'], '教1-102')
        self.assertEqual(labels['仙林/教4-609'], '教4-609')
        self.assertEqual(labels['仙林/教1/entrance/01'], '教1入口 01')
        self.assertEqual(labels['仙林/教1/entrance/02'], '教1入口 02')
        self.assertEqual(labels['仙林/东门'], '东门')
        self.assertEqual(labels['仙林/图书馆'], '图书馆')
        self.assertEqual(labels['仙林/建筑/024'], '未命名建筑 024')
        self.assertEqual(labels['仙林/建筑/024/entrance/01'], '未命名建筑 024 入口')
        self.assertNotIn('教1-102', self.graph['targets'])

    def test_corridor_compaction_keeps_walk_shapes_and_removes_only_small_bends(self):
        counts = self.checks['indoor_routing']['simplification']
        self.assertGreater(counts['nodes_removed'], 0)
        self.assertEqual(counts['nodes_removed'], counts['edges_removed'])
        self.assertLessEqual(counts['max_shortcut_offset_m'], .20)
        self.assertTrue(any(trace for edge, trace in zip(self.graph['edges'], self.graph['shapes'])
                            if edge[-1] == 'path' and self.graph['nodes'][edge[0]][2] != 0))

    def test_outdoor_legacy_view_is_verified_as_bytes(self):
        original = {'format': 'wayfind-graph/1', 'flags': {'walk': 1},
                    'nodes': [[1.0, 2], [3, 4]], 'edges': [[0, 1, 5.0, 1, -1]],
                    'shapes': [[[1.0, 2], [3, 4]]], 'names': [], 'landmarks': [],
                    'entrances': {'b/e': 1}, 'targets': {'b': [1]}}
        combined = deepcopy(original)
        combined['format'] = 'wayfind-graph/2'
        combined['nodes'] = [n + [0, 2.6] for n in original['nodes']] + [[1, 2, 1, 2.6, 'b']]
        combined['edges'][0] += ['path']
        combined['targets']['b/r'] = [2]
        serialized = json.dumps(original, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
        self.assertEqual(outdoor_digest(original, combined), sha256(serialized.encode()).hexdigest())
        combined['nodes'][0][0] = 1  # Value-equal, but an altered legacy byte.
        with self.assertRaisesRegex(ValueError, 'changed the legacy outdoor topology'):
            outdoor_digest(original, combined)

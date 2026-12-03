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

    def test_compiled_indoor_rooms_and_unmodeled_rooms_have_distinct_targets(self):
        graph = self.graph
        self.assertEqual(graph['format'], 'wayfind-graph/2')
        rooms = set(graph['room_targets'])
        self.assertTrue(rooms)
        self.assertTrue(self.checks['indoor_routing']['passed'])
        self.assertEqual(self.checks['indoor_routing']['reachable_rooms'], len(rooms))
        for leaf in ('教1', '教2', '教3', '教4'):
            self.assertTrue(any(r.startswith(f'仙林/{leaf}-') for r in rooms), leaf)
        for rid in rooms:
            self.assertEqual(self.entities[rid]['kind'], 'room')
            self.assertEqual(self.entities[rid]['routing']['id'], rid)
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

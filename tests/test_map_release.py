"""The staged archive is readable without its checkout or observations."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.map.release_assets import (MAP_SOURCE_FILES, QA_FILES, SPACE, SPACE_FILES, TWIN_BASE,
                                    WORLD_BASE, WORLD_PACK, stage_release)
from src.map.release_places import CAMPUS_HEADER, PLACES_FILENAME, PLACES_FORMAT, export_places
from src.world.build import archive_bytes
from twinview_compile.pack import Section, write


class ReleaseAssetsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / 'staged'
        self.source_commit = 'a' * 40
        revision = patch('src.map.release_assets.source_revision', return_value=self.source_commit)
        revision.start()
        self.addCleanup(revision.stop)

        def file(path, data):
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        for name in (*SPACE_FILES, *QA_FILES):
            if name not in ('checks.json', 'network.json'):
                file(Path('build') / SPACE / name, name.encode())
        file(Path('build') / SPACE / 'checks.json', b'{"passed":true}')
        file(Path('build') / SPACE / 'network.json', b'{"format":"wayfind-graph/2"}')
        for name in MAP_SOURCE_FILES:
            file(f'map/{name}', name.encode())
        file('map/layers/buildings.geojson', b'{"type":"FeatureCollection","features":[]}')
        self.places_source = {'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'properties': {'id': '仙林/南门', 'name': '南门', 'aliases': ['正门']},
             'geometry': {'type': 'Point', 'coordinates': [118.9262688, 32.1084656]}},
        ]}
        file('map/layers/places.geojson', json.dumps(self.places_source, ensure_ascii=False).encode())
        # Unrelated files in a reused source checkout must not enter the archive.
        file('map/models/campus.bin', b'obsolete')
        file(Path('build') / SPACE / 'basemap.pmtiles', b'obsolete')
        file('observations/local/source.png', b'reference')
        file('map/layers/work-in-progress.png', b'not authored input')
        # stage_release consumes a read-only pack bound to its independent audit.
        self.world = self.root / 'build' / 'world' / WORLD_PACK
        self.grid = {'crs': 'EPSG:32650', 'origin_easting_northing': [500123.25, 3500123.5],
                     'datum_height_m': 12.5, 'x0': -8, 'z0': -10, 'w': 20, 'h': 30}
        header = {'format': 'njupt-campus-columns', 'version': 1, **self.grid}
        file(f'build/world/{WORLD_PACK}', archive_bytes({CAMPUS_HEADER: json.dumps(header).encode()}))
        self.audit = self.root / 'build/world/audit/report.json'
        file('build/world/audit/report.json', json.dumps({
            'passed': True, 'pack_sha256': sha256(self.world.read_bytes()).hexdigest(),
        }).encode())
        self.twin = self.root / 'build' / 'twin'
        sources = Path(__file__).resolve().parents[1]
        for name in ('map/terrain-region/index.json', 'twin/landscape/vertical-datum.json'):
            file(name, (sources / name).read_bytes())
        region = json.loads((sources / 'map/terrain-region/index.json').read_bytes())
        datum = json.loads((sources / 'twin/landscape/vertical-datum.json').read_bytes())
        write(self.twin, {'materials': [], 'regional_terrain': region, 'vertical_datum': datum}, Section(), Section(), [('0_0', (0, 0, 128, 128), [], Section(), [])])

    def test_stages_exact_twin_pair_with_canonical_space_and_no_unlisted_files(self):
        assets = stage_release(self.root, self.output, 'map-v1.2.3')
        release = json.loads(assets.manifest.read_bytes())
        self.assertEqual(assets.archive.name, 'njupt-map-v1.2.3.tar.gz')
        self.assertEqual(release['formats'], {'twin': 'njupt-twin/2', 'wayfind': 'wayfind-graph/2',
                                             'world': 'luanti-world-pack/1', 'world_places': PLACES_FORMAT})
        self.assertEqual(release['source_commit'], self.source_commit)
        self.assertEqual(release['twin']['base'], 'space/仙林/twin')
        self.assertEqual(release['world'], {'base': 'space/仙林/world', 'pack': 'world.pack', 'places': PLACES_FILENAME})
        world_key = f"{release['world']['base']}/{release['world']['pack']}"
        places_key = f"{release['world']['base']}/{release['world']['places']}"
        expected = json.loads((self.root / 'twin/landscape/vertical-datum.json').read_bytes())
        rights = release['source_notices']
        self.assertEqual(rights['elevation']['attribution'], expected['attribution'])
        self.assertEqual(rights['elevation']['notice'], expected['notice'])
        self.assertIn('opendatacommons.org/licenses/odbl/1-0/', rights['osm_spatial_data']['license'])
        with tarfile.open(assets.archive, 'r:gz') as tar:
            names = set(tar.getnames())
            self.assertEqual(names, {
                'manifest.json', 'map/layers/buildings.geojson', 'map/layers/places.geojson',
                *(f'map/{name}' for name in MAP_SOURCE_FILES),
                *((SPACE / name).as_posix() for name in SPACE_FILES),
                (TWIN_BASE / 'manifest.json').as_posix(), (TWIN_BASE / 'twin.pack').as_posix(), world_key, places_key,
            })
            for name, attachment in (('manifest.json', assets.twin_manifest), ('twin.pack', assets.twin_pack)):
                key = (TWIN_BASE / name).as_posix()
                data = (self.twin / name).read_bytes()
                self.assertEqual(attachment.read_bytes(), data)
                self.assertEqual(tar.extractfile(key).read(), data)
                self.assertEqual(release['artifacts'][key], {'bytes': len(data), 'sha256': sha256(data).hexdigest()})
            self.assertEqual(assets.world_pack.name, 'world.pack')
            self.assertEqual(assets.world_pack.read_bytes(), self.world.read_bytes())
            self.assertEqual((self.output / world_key).read_bytes(), assets.world_pack.read_bytes())
            self.assertEqual(tar.extractfile(world_key).read(), assets.world_pack.read_bytes())
            data = assets.places.read_bytes()
            self.assertEqual(assets.places.name, PLACES_FILENAME)
            self.assertEqual(data, (self.output / places_key).read_bytes())
            self.assertEqual(data, tar.extractfile(places_key).read())
            places = json.loads(data)
            self.assertEqual(places['format'], PLACES_FORMAT)
            self.assertEqual(places['version'], release['map_version'])
            self.assertEqual(places['source_commit'], release['source_commit'])
            self.assertEqual(places['features'], self.places_source['features'])
            self.assertEqual(places['world']['sha256'], release['artifacts'][world_key]['sha256'])
            self.assertEqual(places['world']['bytes'], release['artifacts'][world_key]['bytes'])
            self.assertEqual({k: places['world']['grid'][k] for k in self.grid}, self.grid)
            self.assertEqual(set(release['artifacts']), {name for name in names if name.startswith('space/')})
            for name, receipt in release['artifacts'].items():
                data = tar.extractfile(name).read()
                self.assertEqual(receipt, {'bytes': len(data), 'sha256': sha256(data).hexdigest()})

    def test_missing_or_altered_notices_are_not_staged(self):
        from copy import deepcopy
        file = self.twin / 'manifest.json'
        original = json.loads(file.read_bytes())
        for section, key in [('source','attribution'), ('source','notice'), ('visibility','osm_license')]:
            damaged = deepcopy(original)
            damaged['regional_terrain'][section][key] = 'truncated'
            file.write_text(json.dumps(damaged), encoding='utf-8')
            with self.subTest(field=key), self.assertRaisesRegex(ValueError, 'release notice'):
                stage_release(self.root, self.output, 'map-v1.2.3')
            self.assertFalse(self.output.exists())

    def test_places_export_is_deterministic_and_does_not_guess_walkable_coordinates(self):
        pack = self.world.read_bytes()
        result = export_places(self.root, 'world-v1.0.0', self.source_commit, pack)
        self.assertEqual(result, export_places(self.root, 'world-v1.0.0', self.source_commit, pack))
        places = json.loads(result)
        self.assertEqual(places['coordinates'], {'axis_order': ['longitude', 'latitude'], 'crs': 'EPSG:4326',
                                                 'semantics': 'authored-reference-not-navigation', 'units': 'degrees'})
        self.assertEqual(places['features'], self.places_source['features'])
        grid = places['world']['grid']
        self.assertEqual(grid['axes'], {'+x': 'east', '+z': 'north', '+y': 'up'})
        self.assertEqual(grid['cell_size_m'], 1)
        self.assertEqual(grid['point_to_cell']['z'], 'floor(northing - origin_easting_northing[1])')
        other_grid = archive_bytes({'not-campus.json': b'{}'})
        with self.assertRaisesRegex(ValueError, 'unsupported campus grid'):
            export_places(self.root, 'world-v1.0.0', self.source_commit, other_grid)

    def test_duplicate_or_malformed_places_block_the_release(self):
        layer = self.root / 'map/layers/places.geojson'
        feature = self.places_source['features'][0]
        bad_coordinates = {**feature, 'geometry': {'type': 'Point', 'coordinates': [32, 118]}}
        for features, error in (([feature, feature], 'duplicate authored place ID'),
                                ([bad_coordinates], 'authored WGS84 Point')):
            with self.subTest(error=error):
                layer.write_text(json.dumps({**self.places_source, 'features': features}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, error):
                    stage_release(self.root, self.output, 'map-v1.2.3')
                self.assertFalse(self.output.exists())

    def test_malformed_twin_is_not_staged(self):
        pack = self.twin / 'twin.pack'
        data = pack.read_bytes()
        pack.write_bytes(b'\xff' + data[1:])
        with self.assertRaisesRegex(ValueError, 'DEFLATE'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())

    def test_world_pack_requires_a_passing_audit_of_the_pack_not_the_loose_columns(self):
        original = json.loads(self.audit.read_bytes())
        for update in ({'passed': False}, {'pack_sha256': None}, {'pack_sha256': '0' * 64}):
            with self.subTest(update=update):
                self.audit.write_text(json.dumps({**original, **update}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'world pack'):
                    stage_release(self.root, self.output, 'map-v1.2.3')
                self.assertFalse(self.output.exists())
        self.audit.write_text(json.dumps(original), encoding='utf-8')
        self.world.write_bytes(self.world.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'world pack'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())

    def test_cli_audits_before_staging_and_publishes_the_checked_attachment(self):
        from src.map import release
        from contextlib import redirect_stdout
        import io
        for flags in (['--dry-run'], []):
            with self.subTest(flags=flags), patch.object(release, 'ROOT', self.root), \
                    patch.dict(os.environ, {'MTG': str(self.root / 'offline-source')}), \
                    patch.object(release.subprocess, 'run') as commands, redirect_stdout(io.StringIO()) as stdout:
                release.main(['map-v1.2.3', '--output', str(self.output), *flags])
                calls = [call.args[0] for call in commands.call_args_list]
                modules = [argv[2] for argv in calls if argv[1] == '-m']
                self.assertEqual(modules[-2:], ['src.world', 'src.world.audit'])
                option, mtg = calls[modules.index('src.world')][3:]
                self.assertEqual(option, '--mtg')
                # Windows can spell the same temporary path with a short or long user name.
                self.assertEqual(Path(mtg).resolve(), (self.root / 'offline-source').resolve())
                self.assertIn('build/world/world.pack', calls[modules.index('src.world.audit')])
                world_asset = (self.output / 'world.pack').resolve()
                places_asset = (self.output / PLACES_FILENAME).resolve()
                payload = json.loads(stdout.getvalue())
                self.assertEqual(Path(payload['world_pack']).resolve(), world_asset)
                self.assertEqual(Path(payload['places']).resolve(), places_asset)
                publish = [argv for argv in calls if argv[0] == 'gh']
                if flags:
                    self.assertEqual(publish, [])
                else:
                    self.assertEqual(len(publish), 1)
                    self.assertEqual(publish[0][:4], ['gh', 'release', 'create', 'map-v1.2.3'])
                    attachments = [Path(value).resolve() for value in publish[0][4:publish[0].index('--title')]]
                    self.assertIn(world_asset, attachments)
                    self.assertIn(places_asset, attachments)

    def test_graph_format_is_not_assumed(self):
        graph = self.root / 'build' / SPACE / 'network.json'
        graph.write_bytes(b'{"format":"wayfind-graph/9"}')
        with self.assertRaisesRegex(ValueError, 'routing graph format'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())
        graph.write_bytes(b'{"format":"wayfind-graph/1"}')
        with self.assertRaisesRegex(ValueError, 'routing graph format'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())

    def test_invalid_source_check_or_version_is_not_staged(self):
        with self.assertRaisesRegex(ValueError, 'version'):
            stage_release(self.root, self.output, 'map-v../bad')
        (self.root / 'build' / SPACE / 'checks.json').write_bytes(b'{"passed":false}')
        with self.assertRaisesRegex(ValueError, 'checks'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())

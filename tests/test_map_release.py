"""The staged archive is readable without its checkout or observations."""
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from src.map.release_assets import MAP_SOURCE_FILES, QA_FILES, SPACE, SPACE_FILES, TWIN_BASE, stage_release
from twinview_compile.pack import Section, write


class ReleaseAssetsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / 'staged'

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
        # Unrelated files in a reused source checkout must not enter the archive.
        file('map/models/campus.bin', b'obsolete')
        file(Path('build') / SPACE / 'basemap.pmtiles', b'obsolete')
        file('observations/local/source.png', b'reference')
        file('map/layers/work-in-progress.png', b'not authored input')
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
        self.assertEqual(release['formats'], {'twin': 'njupt-twin/2', 'wayfind': 'wayfind-graph/2'})
        self.assertEqual(release['twin']['base'], 'space/仙林/twin')
        expected = json.loads((self.root / 'twin/landscape/vertical-datum.json').read_bytes())
        rights = release['source_notices']
        self.assertEqual(rights['elevation']['attribution'], expected['attribution'])
        self.assertEqual(rights['elevation']['notice'], expected['notice'])
        self.assertIn('opendatacommons.org/licenses/odbl/1-0/', rights['osm_spatial_data']['license'])
        with tarfile.open(assets.archive, 'r:gz') as tar:
            names = set(tar.getnames())
            self.assertEqual(names, {
                'manifest.json', 'map/layers/buildings.geojson',
                *(f'map/{name}' for name in MAP_SOURCE_FILES),
                *((SPACE / name).as_posix() for name in SPACE_FILES),
                (TWIN_BASE / 'manifest.json').as_posix(), (TWIN_BASE / 'twin.pack').as_posix(),
            })
            for name, attachment in (('manifest.json', assets.twin_manifest), ('twin.pack', assets.twin_pack)):
                key = (TWIN_BASE / name).as_posix()
                data = (self.twin / name).read_bytes()
                self.assertEqual(attachment.read_bytes(), data)
                self.assertEqual(tar.extractfile(key).read(), data)
                self.assertEqual(release['artifacts'][key], {'bytes': len(data), 'sha256': sha256(data).hexdigest()})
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

    def test_malformed_twin_is_not_staged(self):
        pack = self.twin / 'twin.pack'
        data = pack.read_bytes()
        pack.write_bytes(b'\xff' + data[1:])
        with self.assertRaisesRegex(ValueError, 'DEFLATE'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())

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

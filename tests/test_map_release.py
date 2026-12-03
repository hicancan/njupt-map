"""The staged archive is readable without its checkout or observations."""
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory
import unittest

from src.map.release_assets import LEGACY_MODELS, MAP_SOURCE_FILES, QA_FILES, SPACE, SPACE_FILES, TWIN_BASE, stage_release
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
        for source, _ in LEGACY_MODELS:
            file(f'map/models/{source}', source.encode())
        file('observations/local/source.png', b'reference')
        file('map/layers/work-in-progress.png', b'not authored input')
        self.twin = self.root / 'build' / 'twin'
        write(self.twin, {}, Section(), Section(), [('0_0', (0, 0, 128, 128), [], Section())])

    def test_stages_exact_twin_pair_with_legacy_map_and_no_unlisted_files(self):
        assets = stage_release(self.root, self.output, 'map-v1.2.3')
        release = json.loads(assets.manifest.read_bytes())
        self.assertEqual(assets.archive.name, 'njupt-map-1.2.3.tar.gz')
        self.assertEqual(release['formats'], {'twin': 'njupt-twin/2', 'wayfind': 'wayfind-graph/2'})
        self.assertEqual(release['twin']['base'], 'space/仙林/twin')
        with tarfile.open(assets.archive, 'r:gz') as tar:
            names = set(tar.getnames())
            self.assertEqual(names, {
                'manifest.json', 'map/layers/buildings.geojson',
                *(f'map/{name}' for name in MAP_SOURCE_FILES),
                *(f'map/models/{source}' for source, _ in LEGACY_MODELS),
                *((SPACE / name).as_posix() for name in SPACE_FILES),
                *((SPACE / name).as_posix() for _, name in LEGACY_MODELS),
                (TWIN_BASE / 'manifest.json').as_posix(), (TWIN_BASE / 'twin.pack').as_posix(),
            })
            for name, attachment in (('manifest.json', assets.twin_manifest), ('twin.pack', assets.twin_pack)):
                key = (TWIN_BASE / name).as_posix()
                data = (self.twin / name).read_bytes()
                self.assertEqual(attachment.read_bytes(), data)
                self.assertEqual(tar.extractfile(key).read(), data)
                self.assertEqual(release['artifacts'][key], {'bytes': len(data), 'sha256': sha256(data).hexdigest()})
            for source, name in LEGACY_MODELS:
                self.assertEqual(tar.extractfile((SPACE / name).as_posix()).read(), source.encode())
                self.assertIn(name, release['artifacts'])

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
        assets = stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertEqual(json.loads(assets.manifest.read_bytes())['formats']['wayfind'], 'wayfind-graph/1')

    def test_invalid_source_check_or_version_is_not_staged(self):
        with self.assertRaisesRegex(ValueError, 'version'):
            stage_release(self.root, self.output, 'map-v../bad')
        (self.root / 'build' / SPACE / 'checks.json').write_bytes(b'{"passed":false}')
        with self.assertRaisesRegex(ValueError, 'checks'):
            stage_release(self.root, self.output, 'map-v1.2.3')
        self.assertFalse(self.output.exists())

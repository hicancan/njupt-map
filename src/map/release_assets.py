"""Stage the authored map release assets without publishing them."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile

from twinview_compile.pack import FORMAT, PACK_NAME, read_packed_section, validate_pack

SPACE = Path('space', '仙林')
TWIN_BASE = SPACE / 'twin'
SPACE_FILES = ('entities.json', 'network.json', 'indoor.json', 'basemap.pmtiles')
MAP_SOURCE_FILES = ('campus.qgs', 'terrain-grade.json')
LEGACY_MODELS = (('campus.bin', 'models.bin'), ('campus.json', 'models.json'))
QA_FILES = ('basemap.geojson', 'basemap-preview.png', 'checks.json')


@dataclass(frozen=True)
class ReleaseAssets:
    archive: Path
    manifest: Path
    twin_manifest: Path
    twin_pack: Path


def _receipt(data: bytes):
    return {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}


def stage_release(root: Path, output: Path, version: str) -> ReleaseAssets:
    """Package prebuilt data. Does not fetch, create a tag, or contact a release service."""
    if not re.fullmatch(r'map-v[0-9]+\.[0-9]+\.[0-9]+', version):
        raise ValueError('expected release version map-vX.Y.Z')
    authored = root / 'build' / SPACE
    checks = json.loads((authored / 'checks.json').read_bytes())
    if checks.get('passed') is not True:
        raise ValueError('authored map checks failed')
    network = (authored / 'network.json').read_bytes()
    graph_format = json.loads(network).get('format')
    if graph_format not in ('wayfind-graph/1', 'wayfind-graph/2'):
        raise ValueError('unsupported authored routing graph format')
    twin = root / 'build' / 'twin'
    twin_manifest = (twin / 'manifest.json').read_bytes()
    twin_pack = (twin / PACK_NAME).read_bytes()
    layout = json.loads(twin_manifest)
    validate_pack(layout, len(twin_pack))
    for span in (layout['eager'], layout['palette'], *layout['chunks']):
        read_packed_section(twin_pack, span)

    manifest = {
        'map_version': version,
        'built_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'crs': 'EPSG:4326',
        'coordinates': '7-decimal WGS84',
        'formats': {'twin': FORMAT, 'wayfind': graph_format},
        'twin': {'base': TWIN_BASE.as_posix()},
        'layers': {},
        'artifacts': {},
    }
    for path in sorted((root / 'map' / 'layers').glob('*.geojson')):
        data = path.read_bytes()
        manifest['layers'][path.name] = _receipt(data)
        mirrored = output / 'map' / 'layers' / path.name
        mirrored.parent.mkdir(parents=True, exist_ok=True)
        mirrored.write_bytes(data)

    release_space = output / SPACE
    release_space.mkdir(parents=True, exist_ok=True)

    def stage_artifact(path: Path, key: str, data: bytes):
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest['artifacts'][key] = _receipt(data)

    for name in SPACE_FILES:
        stage_artifact(SPACE / name, name, network if name == 'network.json' else (authored / name).read_bytes())
    for source, name in LEGACY_MODELS:
        stage_artifact(SPACE / name, name, (root / 'map' / 'models' / source).read_bytes())
    for name, data in (('manifest.json', twin_manifest), (PACK_NAME, twin_pack)):
        path = TWIN_BASE / name
        stage_artifact(path, path.as_posix(), data)

    qa_space = root / 'build' / 'qa' / SPACE.name
    qa_space.mkdir(parents=True, exist_ok=True)
    for name in QA_FILES:
        shutil.copyfile(authored / name, qa_space / name)
    manifest['qa_artifacts'] = [(Path('build', 'qa', SPACE.name) / name).as_posix() for name in QA_FILES]
    release_manifest = output / 'manifest.json'
    release_manifest.write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n',
                                encoding='utf-8', newline='\n')

    # Keep the existing release root manifest name; the alias is for standalone downloads only.
    twin_manifest_asset, twin_pack_asset = output / 'twin-manifest.json', output / PACK_NAME
    twin_manifest_asset.write_bytes(twin_manifest)
    twin_pack_asset.write_bytes(twin_pack)
    archive = output / f'njupt-map-{version.removeprefix("map-v")}.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        for name in MAP_SOURCE_FILES:
            tar.add(root / 'map' / name, arcname=f'map/{name}')
        for name in manifest['layers']:
            tar.add(output / 'map' / 'layers' / name, arcname=f'map/layers/{name}')
        for source, _ in LEGACY_MODELS:
            tar.add(root / 'map' / 'models' / source, arcname=f'map/models/{source}')
        for name in (*SPACE_FILES, *(name for _, name in LEGACY_MODELS)):
            tar.add(release_space / name, arcname=(SPACE / name).as_posix())
        for name in ('manifest.json', PACK_NAME):
            path = TWIN_BASE / name
            tar.add(output / path, arcname=path.as_posix())
        tar.add(release_manifest, arcname='manifest.json')
    return ReleaseAssets(archive, release_manifest, twin_manifest_asset, twin_pack_asset)

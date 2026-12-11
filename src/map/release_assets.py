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

from .release_notices import release_notices
from .release_places import PLACES_FILENAME, PLACES_FORMAT, WORLD_FORMAT, WORLD_PACK, export_places, source_revision
from twinview_compile.pack import FORMAT, PACK_NAME, read_packed_section, validate_pack

SPACE = Path('space', '仙林')
TWIN_BASE = SPACE / 'twin'
WORLD_BASE = SPACE / 'world'
SPACE_FILES = ('entities.json', 'network.json', 'indoor.json')
MAP_SOURCE_FILES = ('campus.qgs', 'terrain-grade.json')
QA_FILES = ('basemap.geojson', 'basemap-preview.png', 'checks.json')


@dataclass(frozen=True)
class ReleaseAssets:
    archive: Path
    manifest: Path
    twin_manifest: Path
    twin_pack: Path
    world_pack: Path
    places: Path


def _receipt(data: bytes):
    return {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}


def stage_release(root: Path, output: Path, version: str, *, source_commit: str | None = None) -> ReleaseAssets:
    """Package prebuilt data. Does not fetch, create a tag, or contact a release service."""
    if not re.fullmatch(r'map-v[0-9]+\.[0-9]+\.[0-9]+', version):
        raise ValueError('expected release version map-vX.Y.Z')
    authored = root / 'build' / SPACE
    checks = json.loads((authored / 'checks.json').read_bytes())
    if checks.get('passed') is not True:
        raise ValueError('authored map checks failed')
    network = (authored / 'network.json').read_bytes()
    graph_format = json.loads(network).get('format')
    if graph_format != 'wayfind-graph/2':
        raise ValueError('unsupported authored routing graph format')
    twin = root / 'build' / 'twin'
    twin_manifest = (twin / 'manifest.json').read_bytes()
    twin_pack = (twin / PACK_NAME).read_bytes()
    layout = json.loads(twin_manifest)
    validate_pack(layout, len(twin_pack))
    for span in (layout['eager'], layout['palette'], *layout['chunks']):
        read_packed_section(twin_pack, span)

    # The independent full-grid audit must cover the compressed bytes shipped here,
    # not loose generator columns or a previous successful build.
    world = root / 'build' / 'world'
    world_pack = (world / WORLD_PACK).read_bytes()
    audit = json.loads((world / 'audit' / 'report.json').read_bytes())
    if audit.get('passed') is not True or audit.get('pack_sha256') != hashlib.sha256(world_pack).hexdigest():
        raise ValueError('world pack has no passing audit for these bytes')
    source_commit = source_revision(root) if source_commit is None else source_commit
    places = export_places(root, version, source_commit, world_pack)

    manifest = {
        'map_version': version,
        'source_commit': source_commit,
        'built_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'crs': 'EPSG:4326',
        'coordinates': '7-decimal WGS84',
        'formats': {'twin': FORMAT, 'wayfind': graph_format, 'world': WORLD_FORMAT, 'world_places': PLACES_FORMAT},
        'twin': {'base': TWIN_BASE.as_posix()},
        'world': {'base': WORLD_BASE.as_posix(), 'pack': WORLD_PACK, 'places': PLACES_FILENAME},
        'source_notices': release_notices(root, layout),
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

    def stage_artifact(path: Path, data: bytes):
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        manifest['artifacts'][path.as_posix()] = _receipt(data)

    for name in SPACE_FILES:
        stage_artifact(SPACE / name, network if name == 'network.json' else (authored / name).read_bytes())
    for name, data in (('manifest.json', twin_manifest), (PACK_NAME, twin_pack)):
        path = TWIN_BASE / name
        stage_artifact(path, data)

    stage_artifact(WORLD_BASE / WORLD_PACK, world_pack)
    stage_artifact(WORLD_BASE / PLACES_FILENAME, places)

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
    world_pack_asset = output / WORLD_PACK
    world_pack_asset.write_bytes(world_pack)
    places_asset = output / PLACES_FILENAME
    places_asset.write_bytes(places)
    archive = output / f'njupt-map-{version.removeprefix("map-")}.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        for name in MAP_SOURCE_FILES:
            tar.add(root / 'map' / name, arcname=f'map/{name}')
        for name in manifest['layers']:
            tar.add(output / 'map' / 'layers' / name, arcname=f'map/layers/{name}')
        for name in SPACE_FILES:
            tar.add(release_space / name, arcname=(SPACE / name).as_posix())
        for name in ('manifest.json', PACK_NAME):
            path = TWIN_BASE / name
            tar.add(output / path, arcname=path.as_posix())
        for name in (WORLD_PACK, PLACES_FILENAME):
            path = WORLD_BASE / name
            tar.add(output / path, arcname=path.as_posix())
        tar.add(release_manifest, arcname='manifest.json')
    return ReleaseAssets(archive, release_manifest, twin_manifest_asset, twin_pack_asset, world_pack_asset, places_asset)

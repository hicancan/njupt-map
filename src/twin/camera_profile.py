"""Read a camera and, optionally, a frozen score-set shared across revisions."""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path


def load(path, score_set=None):
    path = Path(path)
    camera = json.loads(path.read_bytes())
    if score_set is not None:
        score_set = Path(score_set)
        profile = json.loads(score_set.read_bytes())
        native = (camera['width'], camera['height'])
        if tuple(profile.get('native_size', native)) != native:
            raise ValueError(f'{path.stem}: score-set must use native camera size {native}')
        records = profile.get('frames', profile)
        if 'annotations_file' in profile:
            name = profile['annotations_file']
            if Path(name).name != name or '/' in name or '\\' in name or name in ('.', '..'):
                raise ValueError('annotation file name must refer to a sibling file')
            blob = score_set.with_name(name).read_bytes()
            if sha256(blob).hexdigest() != profile.get('annotations_sha256'):
                raise ValueError('frozen annotation SHA-256 mismatch')
            records = json.loads(blob)
        if path.stem not in records:
            raise ValueError(f'{path.stem}: no annotations in score-set')
        frame = records[path.stem]
        if not frame.get('buildings') or not frame.get('evaluation_polygons'):
            raise ValueError(f'{path.stem}: score-set requires a target and an explicit evaluation window')
        excluded = frame.get('exclude_materials', profile.get('exclude_materials', ()))
        camera['silhouette'] = {**frame, 'exclude_materials': excluded}
        # Embedded alternate regions belong to the embedded score-set.
        camera.pop('additional_regions', None)
    return camera


def target(camera):
    if not camera.get('silhouette'):
        raise ValueError('this camera requires --score-set for semantic rendering or comparison')
    return camera['silhouette']


def excluded_material_ids(camera, manifest):
    """Semantic ID pass only. Missing labels fail closed; do not silently change a benchmark."""
    wanted = set(target(camera).get('exclude_materials', ()))
    present = {material['id']: i for i, material in enumerate(manifest['materials'])}
    missing = wanted.difference(present)
    if missing:
        raise ValueError('pack does not define score-set material IDs: ' + ', '.join(sorted(missing)))
    return {present[name] for name in wanted}

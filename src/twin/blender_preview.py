"""Render the authored pack through the shared Blender preview."""
from importlib.util import find_spec
from pathlib import Path
import sys

# Blender embeds Python; reuse the site package installed by uv on this host.
if find_spec('twinview_compile') is None:
    venv = Path(__file__).resolve().parents[2] / '.venv'
    candidates = [venv / 'Lib' / 'site-packages', *venv.glob('lib/python*/site-packages')]
    sys.path.extend(str(p) for p in candidates if p.is_dir())

from twinview_compile.blender_preview import main

if __name__ == '__main__':
    main(default_building='仙林/教3')

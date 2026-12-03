"""Count hand-written first-party physical lines; generated/vendor/build and reports are excluded."""
import json
from pathlib import Path
base=Path(__file__).resolve().parents[1]
runtime=[*(base/'native').glob('*.hpp'),base/'native/render.cpp',base/'materials/surface.mat',
         *(base/'web').glob('*.mjs'),base/'web/index.html',*(base/'android/src').rglob('*.java'),*(base/'android/src').rglob('*.kt'),*(base/'android/src').rglob('*.cpp')]
support=[base/'native/counter.cpp',base/'CMakeLists.txt',*(base/'tools').glob('*.py'),*(base/'tools').glob('*.ps1'),*(base/'tools').glob('*.mjs'),
         *(base/'tests').glob('*.py'),*(base/'tests').glob('*.mjs'),*(base/'benchmarks/round2').glob('*.py'),*(base/'android/tests').rglob('*.java'),*(base/'android').glob('*.ps1')]
def count(paths):
    return {str(p.relative_to(base)).replace(chr(92),'/'):len(p.read_text(encoding='utf-8').splitlines()) for p in sorted(paths)}
r,s=count(runtime),count(support)
print(json.dumps({'unit':'physical lines, comments and blanks included','runtime':r,'runtime_total':sum(r.values()),'harness_tests_tools':s,'support_total':sum(s.values())},indent=2))

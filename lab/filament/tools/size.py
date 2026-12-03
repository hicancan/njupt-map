"""Measure the actual uncompressed and gzip web distribution size."""
import gzip,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
files=[*sorted((root/'web').glob('*')),*(root/'out/vendor'/n for n in ['filament.js','filament.wasm','surface-web.filamat'])]
rows={p.name:{'bytes':len(p.read_bytes()),'gzip':len(gzip.compress(p.read_bytes(),compresslevel=9,mtime=0))} for p in files}
print(json.dumps({'files':rows,'total':{k:sum(v[k] for v in rows.values()) for k in ['bytes','gzip']}},indent=2))

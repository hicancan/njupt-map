# World Three campus package integration candidate

This source-only branch isolates the historical Scene inputs while retaining the
current main tree as map truth. It does not replace a deployed archive, add review
media, or include the browser application. The previously published v0.2.2 can
only be rebuilt byte-for-byte from ce2af67.

- `truth/historical-inputs.json` pins 84e6b7a and explicitly hashes the data and
  read-only adapters needed by the package build, including components.json.
  The Git objects must be available (for a shallow clone, fetch
  `refs/tags/world-v1.0.26` without checking it out). The entry point materializes
  validated files in an independent temporary directory, never over main.
- Campus form coverage separately pins the 477 forms from 9be44a3; the
  historical Scene still needs its own building_forms.geojson. Author files
  come from the integration checkout, not from the temporary snapshot.
- Build with Linux, Python 3.12, NumPy 2.5.3, Shapely 2.1.2, PyProj 3.8.0,
  SciPy 1.17.0, zstandard 0.25.0 and the original twinview-compile Git
  revision `915fd70e716058056429dd7348426282936a44ab` (compile subdirectory).
  Blender 4.3.2 binary SHA-256 is checked; run
  `npm ci --ignore-scripts --prefix world-three/runtime` for the locked GLB
  export dependencies. This integration does not change the main Python lock.
- BASE is the exact v0.1.2 Three preview archive; PACK is the exact
  world-v1.0.26 world.pack. REFERENCE is the published v0.2.2 archive.
  All three are external artifacts, not installed build outputs.

```sh
OUT=$(mktemp -d)
for run in a b; do
  mkdir "$OUT/$run"
  python world-three/tools/build_campus_skeleton.py \
    --primary-bands --campus-trees --teaching-identity --library-approach \
    --base "$BASE" --pack "$PACK" --out "$OUT/$run/stage" \
    --archive "$OUT/$run/archive.tar.gz" --receipt "$OUT/$run/receipt.json"
done
cmp "$OUT/a/archive.tar.gz" "$OUT/b/archive.tar.gz"
python world-three/tools/check_campus_equivalence.py \
  "$REFERENCE" "$OUT/a/archive.tar.gz" "$(git rev-parse HEAD)"
```

The verification compares all non-manifest member payload hashes. The parsed
manifest can differ only in `ground_source`, and it must match the real producer
commit for each archive. The historical Scene and form-source pins must match
without normalization. A successful comparison is not deployment authorization.

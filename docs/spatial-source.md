# Authored campus map

`map/` is the complete public spatial source. It contains one canonical GeoJSON
text file per authored layer and `map/campus.qgs` for QGIS editing. Coordinates
are WGS84, rounded to seven decimals; features and object keys are sorted by
`properties.id` and enforced by `src/map/format_geojson.py`.

```text
map/
├─ campus.qgs
├─ terrain-grade.json
└─ layers/
   ├─ campuses.geojson buildings.geojson rooms.geojson
   ├─ floor_plates.geojson cores.geojson room_doors.geojson terrain.geojson
   ├─ places.geojson entrances.geojson ways.geojson
   └─ greens.geojson waters.geojson sports.geojson surfaces.geojson
      context_buildings.geojson landscape_exclusions.geojson
```

Public ids use natural path segments: `仙林/教3`, `仙林/梅苑1栋`,
`仙林/教3/6`, `仙林/教3-601`. URLs keep the slash separators; clients must
not percent-encode `/` into `%2F`. Dorm names and their `group` (苑) are
authored attributes; a bare numeric building name is invalid.

Floors are not an authored layer. The build derives `仙林/<building>/<n>` for
`1..levels` from each building and reuses its footprint; a floor's parent is
implied by its id. `levels` counts above-ground floors. An observed `basement_levels` also creates semantic floors `B1`, `B2`, … with level -1, -2, …, without a shape or depth. A building with the spatial declaration `storey_outline: footprint` gives its above-ground floor entities an `outline_hint` that references its authored exterior footprint. This is an approximate plan envelope, not a measured or walkable floor plate. An unlocated room stays in the private facts overlay; no route or window is assigned from a room number alone. Single-kind layers omit `kind`, and the build restores that
layer kind for client outputs. `parent` is the only containment field.
`walk=true`, `bike=true`, and `steps=false` are defaults and appear only for
exceptions.

Every building and place names one category from `src/map/vocabulary.py`, the
one closed list; each category belongs to a group (教学科研, 生活, 餐饮, 购物,
服务, 文体, 交通, 办公) and has a tier, the prominence a map gives it: 1 from
afar, 2 closer, 3 close up. The entities and tiles carry `category`, `group`
and `tier`; clients classify nothing themselves. Building `style_hint` follows
the category defaults in the same file and is stored only for overrides.

`places.geojson` is one layer of points, on campus and around it. Its point inherits the unique building covering it. When a public source also establishes a
floor, its authored `parent` may name that floor in the same building; a conflict,
ambiguous footprint or nonexistent floor does not silently produce an indoor location.
An optional `floor_sector` (north/east/south/west) describes a part of that floor,
not a door direction. An unlocated level stays unknown. A place's id is under `仙林/` inside the
campus wall and under `周边/` outside it. Every place 高德 lists nearby is
authored here unless it is a road name, an address or a closed business;
`bindings/amap.json` says which authored id answers each 高德 place, and
`python -m src.bindings.amap --check` fails if one is left out.

`observations/` contains provider answers and other references. `bindings/`
contains only external id mappings, provenance and route-gate reports. Neither
is read by the authored build. Delete both directories and this still works
(`tests/test_isolation.py` builds a copy without them and compares the bytes):

```powershell
uv run python src/map/format_geojson.py --check
uv run python src/map/build_authored.py
```

The build reads authored layers and grade settings under `map/` and emits `build/space/仙林/entities.json`,
`network.json` and `indoor.json`, plus the authoring checks
`basemap-preview.png`, `basemap.geojson` and `checks.json`. The preview and context-margin
check prove that authored surrounding roads, buildings and water extend beyond
the campus boundary at client zooms. Walking and cycling
permissions, no-bike ways, entrances, dorm grouping, names and levels are
attributes of the authored layers. The high德 route gate is optional evidence:
when `observations/providers/amap/仙林/routes.jsonl` exists its report is written
to `bindings/route-gates.json`; it never changes the map.

Rooms, floor plates and cores (stairs, lifts, toilets) were authored from 23
teaching-building plans and four official library floor diagrams. A plate's
`parent` is its derived floor. An optional surveyed or reviewed room-door point
uses its room as `parent` and an ID of the form `<room>/door/01`. Multiple
documented thresholds are allowed. Where none is authored, Wayfind may infer
a threshold along a room's shared edge with walkable space. Unlisted rooms and
room locations are not invented from a room number or floor address.

`network.json` uses `wayfind-graph/2`: exterior level 0, actual modeled
storeys above or below ground, and elevations in the twin's local vertical
datum. Room and core footprints are subtracted from an existing plate before
the shared Wayfind builder derives an interior path. The outdoor graph is
retained byte-for-byte in its original representation before v2 adds elevation
and edge kind. The provider route gate still checks only this outdoor view.
Indoor checks verify containment, continuity to the campus graph, and that
floor transitions use stairs or lifts, except an at-grade building threshold
between outdoors and indoors. An entrance defaults to the first storey; an
explicit authored `level` can identify a different at-grade storey. Buildings
with no verified plate or no modeled
connection remain routable only to their outdoor access points.

An entity's `id` is the requested place; `routing.id` is its usable network
target. Rooms with a connected threshold target their own room. Other rooms,
floors and places inside a building keep their identity but route only to the
building's outdoor entrance. The diagram-derived walkable network is schematic,
not surveyed wayfinding, accessibility certification, or evacuation guidance.

Optional `network.json` `labels` map existing target IDs to display text. Common
place names and room labels such as `教1-102` never replace lookup keys. Unnamed
features get generic descriptions such as `未命名建筑 024`, not invented common
names. Unnamed entrances retain their authored number when a building has
several; the number does not assert a direction or step-free access. Corridor
paths keep branch points, thresholds and vertical cores. Safe through-chains
store bends in edge shapes. Only small bends (at most 0.20 m before coordinate
rounding) are shortened, and never below the source span's minimum clearance
when checked in metric coordinates.
Marginal paths retain their original trace; the floor diagram does not establish
clearance for a body, mobility device or a surveyed stair landing.
See [the indoor evidence and exclusions](../bindings/indoor-routing.json).
For authoring QA, `uv run python -m src.map.build_authored --indoor-audit build/indoor-audit.json`
writes an optional detailed receipt outside the published space package.

Provider names, branch qualifiers and ids never enter an authored id or name.
Ways with `kind: crossing` remain in
the network for routing but are omitted from the visual preview so
carriageway connectors do not render as ladder rungs.

The `map-vX.Y.Z` release workflow builds and verifies the authored map,
its Twinview scene and its playable world. The archive contains the authored
layers, campus entities, indoor geometry, Graph/2 and both scene packages.
Each artifact receipt is keyed by its exact archive-relative path. The release
manifest declares `formats.twin: "njupt-twin/2"` and
`twin.base: "space/仙林/twin"`; that directory inside the archive holds the
canonical `manifest.json` and `twin.pack` with exact byte sizes and SHA-256
digests. Standalone downloads of the same two files are named
`twin-manifest.json` and `twin.pack`, distinct from the root release manifest.
`formats.wayfind` names the format written in `network.json`; the indoor
graph requires a graph/2 router. Keep the release tag and downstream data
promotion on hold until the clients and data publisher use that format.
The Luanti world has an independent pointer: join `world.base` and
`world.pack` or `world.places` to resolve `space/仙林/world/world.pack`
and `space/仙林/world/places.json` in the archive.
`formats.world` is `luanti-world-pack/1`: one Zstandard-compressed tar with
top-level `luanti/`. The versioned Luanti column schema is documented in
[the world contract](../world/README.md). The standalone release attachment
`world.pack` contains the exact same bytes and can be checked against the
canonical path's `artifacts` SHA-256 and length. A passing per-cell audit
is required for those exact compressed bytes, not merely for the loose columns.
The `places.json` attachment is a GeoJSON FeatureCollection (`njupt-world-places/1`)
with the same release version and source commit, and the paired pack's byte count
and SHA-256. Its points, stable IDs and properties come unmodified from the
authored places layer. Points are `[longitude, latitude]` in WGS84 degrees, not
verified game destinations. `world.grid` describes the packed one-metre Luanti
grid, including projection, origin, datum, bounds and horizontal conversion;
it does not designate a floor, walkable cell, or safe teleport point.
For a local full rehearsal, run
`uv run --locked python -m src.map.release map-v1.2.3 --dry-run`.
The release command fetches the exact `world/minetest-game.rev` from public
Minetest Game over HTTPS with no credentials or redirects. For an offline
rehearsal, set `MTG` to a local Git checkout containing that commit.
The engineering checks and the dry run do not create a release.

A host serving the twin should give the versioned pack
`Content-Type: application/octet-stream` and
`Cache-Control: public, max-age=31536000, immutable, no-transform`.
Verify a single Range returns `206`, the exact `Content-Range` and
`Content-Length`, and **no** HTTP `Content-Encoding` on the pack. The
manifest can be compressed over HTTP independently. Do not substitute GitHub
asset URLs for a Range-verified static data origin.

### Openings used by both the graph and 3D scene

A room threshold in `room_doors.geojson` or a building threshold in
`entrances.geojson` may carry an `opening` with `width_m` and `height_m`,
plus optional `leaves` (1 or 2) and `closed` (boolean). Its existing point
and owner ID are the sole authored location. The renderer receives a derived
aperture descriptor, not a separate layer of relocated coordinates. Setting
`closed` retains the modelled door but removes it from indoor routing; the
exterior label remains a valid destination on the public path outside.
A label or a schematic terminal with no dimensions does not cut a wall.
Rendering an aperture never certifies a step-free entrance: original terrain,
clearance, wall and landing checks still decide the virtual walk itself.

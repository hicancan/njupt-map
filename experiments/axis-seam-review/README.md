# Natural-start walk receipt

A local test, not a game mod or a substitute for looking at the scene. Run from a
checkout containing the candidate commit. Supply a trusted StuDev web stage with
the exact candidate, Playwright for Python, zstandard, and a Chromium build with
JSPI, OPFS and WebGL2. No stock picture or developer teleport is used.

```sh
python experiments/axis-seam-review/test_probe.py
python experiments/axis-seam-review/walk.py \
  --source-commit "$SOURCE" --pack "$PACK" --site "$SITE" --chrome "$CHROME" \
  --engine "$REV" --wasm-sha256 "$WASM" --bridge-sha256 "$BRIDGE" --out "$NEW_DIR"
```

The site argument is the parent of `world/release.json`. Pack, bridge and engine
bytes are verified before loading. Keep the builder's separate source-to-pack
receipt; supplying an arbitrary source name is not a proof of reproducibility.
The runner copies staged assets into a temporary tree, mounts a separate observer
and reduces *visual* load to 480×270, viewing range 24. These frames do not
measure default quality or phone performance. No changes to the game archive,
physics, speed, storage, collision geometry or initial position. Clean context
per line, local origin, actual W key events; the observer points the camera only.

- A / axis: west approach spawn → 鼎新大道 → 图书馆南向 02 外门.
- C / canteen: same prefix past the colonnade → 公园步道 → 一食堂西侧 01 外门.
- B / shops: right turn inside the gate, museum east side, 0468 to the
  lakeside park path and the exterior paving in front of 邮苑书店. This is an
  approximate, independently approved front-of-store stop. It is neither the
  last shop nor a survey of the doorway. No POI or store sign is substituted.

- D / roundhall: natural South Gate approach → Round Hall waterfront → west
  bridgehead; the final position on the approach is **not** a bridge crossing.
- E / lakepath: south entrance → museum route → shaded north shore → eastern
  curve at the 1073/2897 junction; this is a new session, not a canteen excerpt.

Use `--only axis`, `--only shops`, `--only canteen`, `--only roundhall` or `--only lakepath` to collect one route.
Use `--pilot-only` to stop after the first 37 m. Neither can seal a release:
nonzero overall exit is deliberate even on a clean pilot or partial run.
The complete walker also checks the initial segment in the same session.

The high-density check waits at spawn for 13 s without moving, then gives
short W presses (nominally 210 ms). Key release is scheduled independently
of key-down acknowledgement. The browser's actual keyboard events, not the
nominal time, are authoritative. After release, wait for a fresh key-up
observation with known support and evidence of the press or actual movement.
Do not fill missed updates: an observed position gap **or** a press spanning
more than 2 m disqualifies the walk. Multiple stationary presses against a
wall are counted separately from a deliberate pause while keys are up.
The pulse file records 1-based inclusive telemetry bounds for each press.
`before_keyup` is the latest observed frame when key-up was acknowledged by
the browser, not an inferred input timestamp. This is not a speed benchmark.

Coordinates in routes.json are native Luanti x/z (source metres minus 0.5 on
each axis). An entrance radius measures outdoor arrival, not entry or visual
identity. The two door names are pinned to their authored longitude/latitude.
No screenshot or private observation is committed here.

## Reading gate.json

Exit zero only for all five PASS on one pack. Incomplete, unresolved, motion
violations and ambiguous coverage fail closed. Do not combine route results
from different candidate builds. Verify PNGs, JSONL and client logs by SHA-256.
For each line, inspect the view before a stop too: with the camera against a
metre-high wall its near face may be below the bottom of the frame.

* JSONL is chronological from the first supported spawn. One row per received
  simulation globalstep, not per browser repaint. `time` is the engine clock in
  seconds, `clock` integrated dt, and `host_clock` the monotonic receipt time
  relative to the start of that line. Multiple events can share one receipt
  timestamp because logs flush in small batches. `delta_m` is horizontal
  displacement and `key_s` counts simulation time with W down. `w_interval_s`
  measures simulation time since the last horizontal update while W was held;
  unlike `gap_s`, it excludes pauses for screenshots and the initial streaming wait. Repeated positions
  with reported nonzero velocity are not evidence of physical blockage.
* `collision_boxes` are actual loaded node-local boxes plus node coordinates and
  names. The 10 cm forward feeler records a nearby blocker, not a claim that every
  contact is a stuck player. A stall also requires 3 s on W with under 10 cm
  movement and either horizontal speed below 0.1 m/s or a sustained forward
  obstruction with forward speed below 0.1 m/s. The latter catches a slide
  against a pillar without treating a stale moving packet as a stop. `unsupported` includes
  a gap over 17 cm or no resolved supporting top. `flight` combines free-move
  indication with prolonged unsupported hovering, not a client flight API.
* `sweep` consists of independent collision queries on the segment between
  updates, at most 0.5 m apart. These samples do not add observed positions,
  replace missing frames or waive the 2 m maximum gap. They cannot establish
  that a player followed any particular path between packets.
* The client log has the browser's trusted key events, and actual position
  messages delivered by the web bridge, timestamped by the receiving page.
  A bridge teleport is counted as such. Unknown motion provenance is not a
  successful walk. RAF timestamps are separate from both position sources.
  Their count is **not** a measured gameplay frame rate.


## Recheck and package

From the QA checkout run `python experiments/axis-seam-review/join.py --pack "$PACK" --site "$SITE" --source "$SOURCE" --out "$NEW_DIR" RUN/gate.json`. Alternatively pass one full gate.json per separately captured route with no overlaps. A full run starts five independent browser contexts. Partial runs exit nonzero intentionally; a single line counts only when the status is PASS, reason reached, with all other lines not_run. The join compares the exact runtime, launcher, bridge, observer, driver, JSON waypoints, engine, pack and source pins before validating the separately authored corridor policy. Every walk needs a continuous collision trace and trusted W-key events; no historical trail substitution or re-use of a shared prefix. The resulting `walk-evidence.zip` preserves trace, PNG, pulse, client and RAF paths verbatim for offline rechecking. Unzip into a new directory and rerun `src.world.release_walk` with the archived `walk-gate.json`, known independent `world/five-route-policy.json`, and exact matching source/pack. Never trust an arbitrary archive as policy input.

## Local driver recovery

To reproduce the smoke fixture from StuDev v5.1.6, supply a native Git checkout
with the pinned upstream commit, and an assets root containing the public
`https://studev.cn/world/assets/<engine-or-bridge>/<filename>` objects listed in
`stage_browser.py`. All immutable source and engine identities are checked. From
this folder, use Node 24.24.0, Python with Playwright + zstandard, and zstd CLI:

```sh
python stage_browser.py --studev "$STUDEV_REPO" --assets "$ASSETS" --pack "$PACK" --site "$FRESH_SITE"
```

This is an isolated embedded fixture using the runtime, protocol, launch mode
and bridge from the pinned release; only TypeScript syntax and module paths are
adapted. It exercises a natural spawn. It never opens a place ID and does not
stage the arrivals index. Do not deploy this fixture or use its elapsed time as
a production-device performance figure.

## Position gaps and photographs

Use the same QA checkout for the driver, join and validator. The new driver
pins the validator as well as the runner. Do not re-sign earlier passes with
a newer checker or fill in missing times. This is a change to evidence, not
to Luanti, the production bridge, game geometry, route policy or performance
profiling. The runner observes the real W walk under the same diagnostic
24-node view, not the production draw-distance profile.

Inside `walk-evidence.zip`, each route's existing `client` reference in
`walk-gate.json` pins a single `<route>/<route>-client.json` by SHA-256. No
second unbound sidecar is needed. Inspect e.g.:

```sh
unzip -p walk-evidence.zip canteen/canteen-client.json | jq '{
  clock, captures, bridge_audit, messages: (.raw_positions | length)
}'
```

- `raw_positions` retains the complete `[studev-position] …` records split
  from the iframe terminal stream, before parsing, with iframe receipt times.
  No other terminal text is logged. These are **not** the Lua emission times.
  `positions` retains the parent page's received messages. Compare epochs as
  `clock.iframe_origin_ms + raw_positions[i].ms` and
  `clock.outer_origin_ms + positions[i].ms`. Origin means browser
  `performance.timeOrigin`; offsets are `performance.now()`. Keys already use
  the sum in milliseconds. A missing, reordered or unequal stream prevents a
  seal. No observer polls the game per frame or alters its reporting cadence.
- `captures` binds the PNG's kind, actual hash and last observed frame to
  `pause_ms` (begin prescribed settle), `shutter_ms` (begin screenshot call)
  and `end_ms` (return from that call). These are times since the host
  monotonic route start; multiply trace `host_clock` and pulse times by 1000
  for this same scale. They do not prove a particular physical display time.
  Two `clock.sync` calls bracket each browser epoch sample with host times.
  Intersect `[epoch_ms-after_ms, epoch_ms-before_ms]` for the offset range;
  if empty or wider than 50 ms no photographic pause is credited. We do not
  assume that the engine clock is aligned.
- `bridge_audit.windows` lists every photo separately. To count stationary
  time, a real screenshot and both neighbouring positions must exist. Its
  time must be quiet in both streams, free of W and host presses, and
  bracketed by stationary simulation reports (including the next batch).
  Residual movement while settling can disqualify the settle window even
  when the shutter alone qualifies. Never discount the uncertain clock edges.
- `bridge_audit.gaps` lists the zero-based earlier message index, both raw
  intervals, 3D displacement, intersected stationary time and the remaining
  interval. Includes gaps over 1 s, intervals over 2 m and all credited
  pauses. Time before the first key is annotated, not silently deducted.
  `needs_review` flags an interval for inspection, not a diagnosis of a
  collision or a dropped display frame. Bridge reports are movement-triggered,
  not heartbeats. The seal independently rechecks these figures after the
  PNG, trace, keys, pulse and client hashes. No time is removed from the
  simulation: the 1 s post-initialization sample, 2 m movement and pulse caps,
  material, support, sweep and ordered corridor requirements are unchanged.

**Historical example.** The reported 4.006 s T3 South Gate gap is
*unreproduced; cause undetermined*. The original raw attachment was not
available. A separate diagnostic over 417.6 m recorded 471 W pulses and 760
matching inner/outer positions. A different 3.829 s interval at the dining
hall overlapped a 3.624 s settle-and-capture window. This does not explain
the earlier report. The original signed ZIPs were not altered.

For offline regressions, run `python -m pytest -q tests/test_world_release_walk.py
tests/test_world_bridge_clock.py` at the repository root. With the runner
dependencies installed, run `python -m unittest test_probe` in this directory.

# 文苑路分数路面：opt-in 候选

Fixed-boundary 1/8 m runtime asphalt support inside the frozen 11 m route
buffer. It does not replace authored terrain, move the camera, add a routed
outdoor way, or alter frozen integer columns. The earlier unconstrained v1 was rejected
because it introduced 48 new boundary gaps above 0.4 m. gate-v2.json is the
constrained candidate. Same-grade transitions are limited to 3/8 m; a boundary
between different semantics cannot exceed the larger of 3/8 m or the already
modeled jump. Widening this buffer is not proven feasible.

Build with the project's locked dependencies and the declared commit of
Minetest Game checked out locally:

    python -m src.world --mtg /path/to/minetest_game --output build/constrained-v2 --finished-grade experiments/finished-grade/gate-v2.json

Build an otherwise identical probe baseline without --finished-grade.
The sidecar is opt-in; an ordinary build stays on legacy geometry. Integer
columns alone no longer capture rendered and playable grade inside this
experiment. The original 4×4 ink mask is composited into the cap's upper face.
Raised fixtures, tree roots and registered landmarks within the cap scope
cause the build to fail rather than silently moving them. The area still has
an inherited edge of up to 0.50 m against other surfaces. This is a modeled
transition, not a surveyed street curb.

Exact-pack check and native readback:

    PYTHONPATH=. python experiments/finished-grade/analyze.py build/base/world.pack build/constrained-v2/mods/campus/finished.json
    PYTHONPATH=. python experiments/finished-grade/native_probe.py build/base/world.pack build/constrained-v2/world.pack /path/to/luantiserver build/native-v2 --readback-only
    PYTHONPATH=. python experiments/finished-grade/analyze.py build/base/world.pack build/constrained-v2/mods/campus/finished.json --receipts build/native-v2

The native probe's optional no-player object sweep is not a player acceptance
test. Review the real client player's bidirectional walks, the fixed-photo
comparisons, and the other release gates separately.

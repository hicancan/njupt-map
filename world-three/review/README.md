# Preference questions

This is a separate readout, not a replacement or a combined beauty score.
The same original eye, aim, field of view, crop, readable-sign masks and
reference apply to both versions. Never choose a view to favor a renderer.

For each case show anonymized image A, anonymized image B, and a real reference
from the same site (state documented viewing offsets). Independently shuffle
left/right for every case and reviewer. Ask both:

1. Which image looks more like the real campus? A / B / tie / neither.
2. Which image would you rather walk into? A / B / tie / neither.

Ask for one short visual reason per answer; mix cases and hide build/engine
labels and metadata. Keep the shot assignment and version key separately from
the export. Do not send previous answers to the fresh reviewer. Lock submissions
before opening the key, then report the separate A/B/tie/neither tallies in
build labels. Two cases are a qualitative checkpoint, not broad statistical
proof. Prior unaided recognition and photo matching tests retain their exact
questions and frozen features. Private reference files stay off this branch.

## Full comparison panel

Recruit at least four new independent reviewers: Default and P17 each provide
two. Exclude anyone who judged the earlier volumes or built either scene.
Each reviewer receives both versions for the same complete set of frozen
cameras. Keep unaided recognition first, then photo pairing, then A/B
preferences so the reference cannot leak into the unaided round. For A/B
preferences randomize sides per camera and reviewer (not only once per roll).
Record ties and neither; do not count them as losses for either renderer.

Use `preference.py panel` after collecting and locking ballots. Input is a
private JSON with `cameras` and `reviewers`. Each reviewer has a stable anonymous
`id`, `team`, `fresh: true`, `built_scene: false`, `preference_key`,
`preference_answers`, and `recognition` keyed by camera. Each recognition
entry has paired `baseline` and `candidate` counts for `correct_match`,
`structure_hit`, and `unaided_exact`. Keep raw answer and result-key bindings
in the private review repo. Report one row per reviewer, the within-reviewer
difference for every metric, and how many reviewers favor each direction or
tie. Prior volumes are historical baseline context, not unpaired controls.

"""Audit the separate teaching court context, without asserting an open door."""
import argparse
import json
from pathlib import Path

from audit_teach2_approach import (
    GateScene, LOCKED_PROFILE_SHA256, PACK_SHA256, audit_walk_strip, digest, save,
)
from lecture_court import trace, outline, ENTRY, DOOR_SPUR


def freeze(pack, profile, build, out):
    if digest(pack) != PACK_SHA256 or digest(profile) != LOCKED_PROFILE_SHA256:
        raise ValueError("wrong teaching court topography or framing input")
    stage = build/"stage"
    manifest = json.loads((stage/"manifest.json").read_bytes())
    ctx = stage/"context.json"
    if digest(ctx) != manifest["context"]["sha256"] or not {
        "lecture-east","lecture-court"}.issubset(manifest["cameras"]):
        raise ValueError("expected a built lecture court diagnostic")
    if any(digest(stage/m["file"]) != m["sha256"] for m in manifest["models"]):
        raise ValueError("mismatched diagnostic model")
    scene = GateScene(pack)
    route, segments, point, spur = trace(scene)
    body = outline(scene)
    context = json.loads(ctx.read_bytes())
    if body["entity"] not in context["proxies"]:
        raise ValueError("low teaching block no longer rendered as mapped proxy")
    collision = build/"collision.json"
    result = audit_walk_strip(scene, context, json.loads(collision.read_bytes()),route)
    result.update(schema="world-three-lecture-court-qa/v1",
                  segments=segments, building=body, excluded_entrance=ENTRY,
                  excluded_spur=DOOR_SPUR, fork_to_entrance_m=round(spur.length,6),
                  portal_geometry="unsupported; no door was created",
                  source_commit=manifest["source_commit"],
                  input_sha256=dict(pack=PACK_SHA256,profile=LOCKED_PROFILE_SHA256,collision=digest(collision)),
                  stage_files={p.relative_to(stage).as_posix():digest(p)
                               for p in sorted(stage.rglob("*")) if p.is_file()})
    out.parent.mkdir(parents=True,exist_ok=True)
    save(out,result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("pack","profile","build","out"):
        p.add_argument("--"+name,type=Path,required=True)
    freeze(**vars(p.parse_args()))

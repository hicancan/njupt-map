"""Assemble an exact-package postcard deck from separately verified camera captures."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from PIL import Image

from src.map.authored import ROOT


def digest(path):
    with path.open("rb") as stream:
        from hashlib import file_digest
        return file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def assemble(roster, pack, intake, out, previous=None):
    """Only review receipts bound to both images can count.

    This does not locate cameras or replace the production camera/physics audits.
    """
    entries = roster["cards"]
    ids = [entry["scene"] for entry in entries]
    if (roster["schema"] != "world-postcard-roster/1" or len(entries) != 20
            or len(set(ids)) != 20 or [e["number"] for e in entries] != list(range(1, 21))
            or any(not re.fullmatch(r"xl_(gro|air)_[a-z0-9_]+", i) for i in ids)
            or roster["required_passes"] != 16):
        raise ValueError("expected the fixed 20 postcard slots with a 16-card review target")
    pack_sha = digest(pack)
    # Per-pack destination prevents old pairs from surviving a later missing input.
    out = out / pack_sha
    out.mkdir(parents=True, exist_ok=True)
    cards = []
    for entry in entries:
        scene = entry["scene"]
        bundle = intake / scene
        pair_path = out / f"{entry['number']:02d}-{scene}.png"
        pair_path.unlink(missing_ok=True)
        row = dict(entry, state="unavailable", pair=None, reason="no capture receipt")
        cards.append(row)
        if not (bundle / "capture.json").is_file():
            continue
        capture = read(bundle / "capture.json")
        if capture.get("eligibility") != "aligned":
            row["reason"] = "camera alignment not accepted"
            continue
        if capture.get("scene") != scene or capture.get("pack_sha256") != pack_sha:
            row["reason"] = "capture is from another scene or package"
            continue
        if not all(re.fullmatch("[0-9a-f]{64}", str(capture.get(k, "")))
                   for k in ("camera_receipt_sha256", "binding_sha256", "reference_sha256")):
            row["reason"] = "missing camera, binding, or reference provenance"
            continue
        game, pano = bundle / "game.png", bundle / "panorama.png"
        if not (game.is_file() and pano.is_file()):
            row["reason"] = "image missing"
            continue
        if digest(pano) != capture["reference_sha256"] or digest(game) != capture.get("game_sha256"):
            row["reason"] = "capture image hashes do not match the receipt"
            continue
        with Image.open(game) as a, Image.open(pano) as b:
            if a.size != b.size or min(a.size) < 200:
                row["reason"] = "unequal crops or images too small"
                continue
            canvas = Image.new("RGB", (a.width * 2, a.height))
            # Opaque and unlabelled scene content only; the report is not shown to the reviewer.
            order = ("game", "panorama") if int(sha256(f"{scene}:{pack_sha}".encode()).hexdigest(), 16) % 2 else ("panorama", "game")
            for i, picture in enumerate((a, b) if order[0] == "game" else (b, a)):
                canvas.paste(picture.convert("RGB"), (i * a.width, 0))
            canvas.save(pair_path)
        pair_sha = digest(pair_path)
        row.update(state="unreviewed", pair=pair_path.name, pair_sha256=pair_sha,
                   order=list(order), reason="independent blind review not recorded")
        if not (bundle / "review.json").is_file():
            continue
        review = read(bundle / "review.json")
        defects, identified = review.get("material_mismatches"), review.get("identified_place")
        if (review.get("pair_sha256") != pair_sha or review.get("blind") is not True
                or not capture.get("builder") or not review.get("reviewer")
                or review.get("reviewer") == capture["builder"]
                or not isinstance(identified, str) or not identified.strip()
                or not isinstance(defects, list) or any(not isinstance(d, str) or not d.strip() for d in defects)
                or not isinstance(review.get("identity_correct"), bool)):
            row["reason"] = "invalid blind review for these exact pixels"
            continue
        passed = review["identity_correct"] and not defects
        row.update(state="pass" if passed else "fail", reason=None if passed else "place or visible design mismatch",
                   identified_place=identified, material_mismatches=defects)
    paired = sum(bool(row["pair"]) for row in cards)
    reviewed = sum(row["state"] in ("pass", "fail") for row in cards)
    passes = {row["scene"] for row in cards if row["state"] == "pass"}
    old_passes = {row["scene"] for row in (previous or {}).get("cards", ()) if row["state"] == "pass"}
    regressed = sorted(old_passes - passes)
    report = {
        "schema": "world-postcard-report/1",
        "pack_sha256": pack_sha, "total": len(cards), "paired": paired, "reviewed": reviewed,
        "pass": len(passes), "required_passes": roster["required_passes"], "regressed": regressed,
        "review_target_met": reviewed == len(cards) and len(passes) >= roster["required_passes"] and not regressed,
        "cards": cards,
    }
    (out / "postcard-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--intake", type=Path, required=True, help="QA captures, one directory per scene")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="previous accepted postcard-report.json")
    parser.add_argument("--require-complete-review", action="store_true")
    args = parser.parse_args()
    report = assemble(read(ROOT / "world/postcards.json"), args.pack, args.intake,
                      args.out, read(args.previous) if args.previous else None)
    print(f"{report['paired']}/20 paired; {report['reviewed']}/20 reviewed; "
          f"{report['pass']}/20 pass; {len(report['regressed'])} regressions")
    if args.require_complete_review and not report["review_target_met"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

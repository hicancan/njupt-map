"""Anonymous, independently randomized A/B ballots; source files remain private."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import random
import secrets
import zipfile

from PIL import Image

FIELDS = ("more_like_campus", "rather_walk_into")
OPTIONS = ("A", "B", "tie", "neither")


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def digest(content):
    return hashlib.sha256(content).hexdigest()


def png(path):
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError("Use normalized and manually de-identified PNG inputs")
        output = io.BytesIO()
        image.convert("RGB").save(output, format="PNG", compress_level=9)
        return output.getvalue(), image.size


def prepare(spec, packet, key, rng=None):
    rng = rng or random.SystemRandom()
    cases = spec["cases"]
    if not cases or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Missing or duplicated frozen camera ID")
    if any(c.get("names_masked") is not True for c in cases):
        raise ValueError("All three inputs need photographic de-identification")
    cases = list(cases)
    rng.shuffle(cases)
    files, answers, truth = {}, {}, {}
    for i, c in enumerate(cases, 1):
        tag = f"Q{i:02}"
        candidates = ["baseline", "candidate"]
        rng.shuffle(candidates)
        result = {role: png(Path(c["images"][role])) for role in (*candidates, "reference")}
        if result["baseline"][1] != result["candidate"][1]:
            raise ValueError("A/B viewport and crop sizes differ")
        layout = {"A": candidates[0], "B": candidates[1], "reference": "reference"}
        truth[tag] = {"camera": c["id"], "mapping": layout, "pose_sha256": c["pose_sha256"],
                      "input_sha256": {role: digest(raw) for role, (raw, size) in result.items()}}
        for label, role in layout.items():
            files[f"{tag}/{label}.png"] = result[role][0]
        answers[tag] = {field: {"choice": "", "reason": ""} for field in FIELDS}
    files["answers.json"] = encoded(answers)
    files["README.txt"] = (
        "每题的 reference 是实景，取景角度可能略有不同。A、B 不标版本。\n"
        "请分开答：哪张更像真实校园？哪张更想走进去？\n"
        "每题各填 A / B / tie（平手）/ neither（都不选），再写一句画面理由。\n"
    ).encode()
    if packet.exists() or key.exists():
        raise FileExistsError("Refusing to replace a frozen ballot or its key")
    with zipfile.ZipFile(packet, "x") as archive:
        for name, content in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with key.open("xb") as file:
        key.chmod(0o600)
        file.write(encoded({"packet_sha256": digest(packet.read_bytes()), "cases": truth}))


def tally(truth, answers):
    if set(truth["cases"]) != set(answers):
        raise ValueError("Missing or unexpected answer")
    totals = {field: dict.fromkeys(("baseline", "candidate", "tie", "neither"), 0) for field in FIELDS}
    for case, result in answers.items():
        if set(result) != set(FIELDS):
            raise ValueError("Keep the two preference questions separate")
        for metric, ballot in result.items():
            chosen = ballot.get("choice")
            if chosen not in OPTIONS or not str(ballot.get("reason", "")).strip():
                raise ValueError("Missing ballot choice or visual reason")
            totals[metric][truth["cases"][case]["mapping"].get(chosen, chosen)] += 1
    return totals


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest="command", required=True)
    gen = cmds.add_parser("prepare")
    for field in ("spec", "packet", "key"):
        gen.add_argument(field, type=Path)
    score = cmds.add_parser("score")
    for field in ("key", "answers"):
        score.add_argument(field, type=Path)
    a = cli.parse_args()
    if a.command == "prepare":
        prepare(json.loads(a.spec.read_bytes()), a.packet, a.key)
    else:
        print(encoded(tally(json.loads(a.key.read_bytes()), json.loads(a.answers.read_bytes()))).decode(), end="")

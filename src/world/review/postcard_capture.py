"""Capture the fixed release roster serially, using accepted camera bindings."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from PIL import Image

from src.map.authored import ROOT
from .camera import recipe, supported
from .capture import capture, validate_controls
from .gate import load_frame
from .postcards import digest, read


def plan(card, intent, binding, sources, bindings_dir):
    scene = card["scene"]
    if not supported(binding):
        raise ValueError("no independently supported registered camera")
    if intent.get("view_status") != "framed":
        raise ValueError("no approved frustum for this scene")
    if intent.get("source_format") != "png":
        raise ValueError("postcards require the registered PNG source")
    directory = sources / scene
    expected = intent["faces_sha256"]
    if set(expected) != set("frblud"):
        raise ValueError("six pinned faces are required")
    widths = set()
    for face, sha in expected.items():
        path = directory / f"{face}.png"
        if digest(path) != sha:
            raise ValueError(f"{face} face differs from its registered hash")
        with Image.open(path) as im:
            if im.format != "PNG" or im.width != im.height:
                raise ValueError(f"{face} face must be a square PNG")
            widths.add(im.width)
    if len(widths) != 1:
        raise ValueError("cube faces have different sizes")
    validate_controls(bindings_dir / "visual" / f"{scene}.json", scene, binding, expected)
    config = recipe(scene, binding, intent["ath"], intent["atv"], **intent["frustum"])
    return config, directory


def run(roster, pack, sources, views, bindings, output, *, www=None, chrome=None, dry_run=False):
    """No guesses: preserve a reason for each roster slot that cannot be captured."""
    measurements = bindings.parent
    registered = read(bindings)["scenes"]
    intents = read(views)["views"]
    pack_sha = digest(pack)
    binding_sha = digest(bindings)
    root = output / pack_sha
    root.mkdir(parents=True, exist_ok=True)
    summary = {}
    for card in roster["cards"]:
        scene = card["scene"]
        view = intents.get(scene, {})
        binding = registered.get(scene, {})
        try:
            cfg, faces = plan(card, view, binding, sources, measurements)
            if dry_run:
                summary[scene] = {"state": "ready", "camera": cfg}
                continue
            builder = view.get("builder")
            if not isinstance(builder, str) or not builder.strip():
                raise ValueError("missing builder for independent review")
            raw = root / "capture" / scene
            if not raw.exists():
                from playwright.async_api import Error as BrowserError
                raw.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=raw.parent, prefix=".attempt-") as temp:
                    attempt = Path(temp) / scene
                    try:
                        capture(www, pack, cfg, attempt, chrome, faces, binding["input_sha256"], face_ext="png")
                        load_frame(attempt)
                    except BrowserError as error:
                        raise RuntimeError("browser capture failed: " + str(error)) from error
                    attempt.rename(raw)
            frame = load_frame(raw)
            if (frame["camera"] != cfg or frame["pack_sha256"] != pack_sha
                    or frame["ground_control_sha256"] != binding["input_sha256"]
                    or frame["faces_sha256"] != view["faces_sha256"]):
                raise ValueError("saved frame does not match the registered attempt")
            dest = root / "intake" / scene
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(raw / "game.png", dest / "game.png")
            shutil.copyfile(raw / "reference.png", dest / "panorama.png")
            receipt = dict(scene=scene, eligibility="aligned", builder=builder,
                           pack_sha256=pack_sha, game_sha256=frame["game_sha256"],
                           reference_sha256=frame["reference_sha256"], binding_sha256=binding_sha,
                           camera_receipt_sha256=digest(raw / "capture.json"))
            (dest / "capture.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            summary[scene] = {"state": "captured", "receipt": receipt}
        except (KeyError, OSError, TypeError, ValueError, RuntimeError) as error:
            summary[scene] = {"state": "unavailable", "reason": str(error)}
            # A previous run might have used other pose data for this exact pack.
            if not dry_run:
                (root / "intake" / scene / "capture.json").unlink(missing_ok=True)
    (root / ("capture-plan.json" if dry_run else "capture-report.json")).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("pack", "sources", "views", "bindings", "out"):
        parser.add_argument(f"--{arg}", required=True, type=Path)
    parser.add_argument("--www", type=Path)
    parser.add_argument("--chrome")
    parser.add_argument("--dry-run", action="store_true")
    a = parser.parse_args()
    if not a.dry_run and (not a.www or not a.chrome):
        parser.error("--www and --chrome are required to capture")
    summary = run(read(ROOT / "world/postcards.json"), a.pack, a.sources, a.views, a.bindings,
                  a.out, www=a.www, chrome=a.chrome, dry_run=a.dry_run)
    print(json.dumps({sid: row["state"] for sid, row in summary.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Reproduce the four round-two views from a compiled scene, without observation images."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def selected_rooms(rooms):
    # Rank the actual identifiers, independent of enumeration order.
    indices = sorted(range(len(rooms)), key=lambda i: (hashlib.sha256(rooms[i].encode()).digest(), rooms[i]))
    return sorted(indices[:len(indices) // 2])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--render", type=Path, required=True, help="Built Rust render executable")
    ap.add_argument("--data", type=Path, required=True, help="Compiled pack directory")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    root = Path(__file__).resolve().parent
    manifest = json.loads((args.data / "manifest.json").read_text(encoding="utf-8"))
    lights = selected_rooms(manifest["rooms"])
    args.out.mkdir(parents=True, exist_ok=True)
    for cam, hhmm, ids, filename in (
        ("gate", "12:00", [], "A-南门广场与圆楼.png"),
        ("teaching", "12:00", [], "B-教学组团俯瞰.png"),
        ("teaching", "17:30", [], "C-教学组团-1730.png"),
        ("teaching", "20:00", lights, "D-教学组团-2000.png"),
    ):
        subprocess.run([
            str(args.render.resolve()), "--data", str(args.data), "--camera", str(root / (cam + ".json")),
            "--time", f"2026-09-21T{hhmm}:00+08:00", "--lights", json.dumps(ids, separators=(",", ":")),
            "--out", str(args.out / filename)
        ], check=True)


if __name__ == "__main__":
    main()

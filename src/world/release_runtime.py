"""Fail closed on unknown fingerprint consumers or an inactive mounted world mod."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

import zstandard

from .release_diff import CAMPUS, digest

MODS = "luanti/games/njupt/mods/"
LIFE = MODS + "campus_life/"
DEPENDENCIES = {
    "campus_life": ("campus.json", "campus.bin", "finished.json", "bridge.json"),
}
REQUIRED_ACTIVATION = {
    "campus_life": frozenset({
        "campus_life/mobility",
        "campus_life/soundscape:actual-engine-call",
        "campus_life/nature:actual-bird-particle",
    }),
}
HASH_API = re.compile(rb"\b(?:core|minetest)\s*[.]\s*(?:sha1|sha256)\b")
SHUTDOWN = re.compile(
    r"\b(?:disabled|disabling|switched off|self.check failed|fingerprint mismatch|fingerprint.*invalid)\b",
    re.I,
)
TAG = re.compile(r"\[([\w-]+)\]")
UNSCOPED_FAILURE = re.compile(
    r"\bmod(?:pack)?\b.{0,160}\b(?:disabled|disabling|unloaded|could not load|failed to load)\b"
    r"|\bfingerprint (?:mismatch|check failed)\b", re.I,
)


def inspect(pack):
    consumers, mods, data = set(), set(), {}
    targets = {CAMPUS + n for keys in DEPENDENCIES.values() for n in keys} | {LIFE+"tracks.json"}
    with pack.open("rb") as f, zstandard.ZstdDecompressor().stream_reader(f) as reader:
        with tarfile.open(fileobj=reader, mode="r|") as archive:
            for item in archive:
                name = item.name
                if not item.isfile() or not name.startswith(MODS):
                    continue
                relative = name[len(MODS):]
                parts = relative.split("/")
                if parts[-1] == "init.lua":
                    # Nested MTG modpacks are named by their immediate mod directory.
                    mods.add(parts[-2])
                if name in targets or name.endswith(".lua"):
                    with archive.extractfile(item) as payload:
                        raw = payload.read()
                    if name.endswith(".lua") and HASH_API.search(raw):
                        consumers.add(parts[-2])
                    if name in targets:
                        if name in data:
                            raise ValueError(f"duplicate fingerprint input: {name}")
                        data[name] = raw
    if consumers != DEPENDENCIES.keys():
        raise ValueError(f"world fingerprint coverage changed; register or review consumers: {sorted(consumers)}")
    fingerprints = json.loads(data[LIFE+"tracks.json"])["fingerprint"]
    missing = [k for k in DEPENDENCIES["campus_life"] if CAMPUS + k not in data]
    if missing:
        raise ValueError(f"missing protected campus data: {', '.join(missing)}")
    expected = {k: hashlib.sha1(data[CAMPUS+k]).hexdigest() for k in DEPENDENCIES["campus_life"]}
    if fingerprints != expected:
        names = sorted(k for k in fingerprints.keys() | expected.keys() if fingerprints.get(k) != expected.get(k))
        raise ValueError(f"campus_life fingerprint mismatch: {', '.join(names)}")
    return mods, expected


def disabled_lines(logs, mods):
    return [line for log in logs for line in log.splitlines()
            if (mods.intersection(TAG.findall(line)) and SHUTDOWN.search(line))
            or UNSCOPED_FAILURE.search(line)]


def verify(pack, runtime, logs):
    mods, fingerprints = inspect(pack)
    candidate = digest(pack)
    if runtime["pack_sha256"] != candidate:
        raise ValueError("runtime proof was not run on the exact pack")
    missing = mods - set(runtime["loaded_mods"])
    if missing:
        raise ValueError(f"runtime did not load packaged mods: {sorted(missing)}")
    observations = set(runtime["active_mods"] or [])
    for mod, required in REQUIRED_ACTIVATION.items():
        missing = required - observations
        if missing:
            raise ValueError(f"runtime did not prove guarded mods active ({mod}): {sorted(missing)}")
    if not logs:
        raise ValueError("runtime logs are required to check module shutdown")
    bad = disabled_lines(logs, mods)
    if bad:
        raise ValueError("world mod shutdown or self-check failure:\n" + "\n".join(bad))
    return {"status":"passed","pack_sha256":candidate,"loaded_mods":sorted(mods),
            "active_guarded_mods":sorted(DEPENDENCIES),"fingerprints":fingerprints,
            "runtime_logs_checked":len(logs)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack",type=Path,required=True)
    p.add_argument("--runtime",type=Path,required=True)
    p.add_argument("--log",type=Path,action="append",required=True)
    p.add_argument("--receipt",type=Path,required=True)
    a=p.parse_args()
    r=verify(a.pack,json.loads(a.runtime.read_bytes()),
             [path.read_text(encoding="utf-8",errors="replace") for path in a.log])
    a.receipt.write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(f"passed: {len(r['loaded_mods'])} loaded mods, {len(r['active_guarded_mods'])} active fingerprint consumer(s)")


if __name__=="__main__":
    main()

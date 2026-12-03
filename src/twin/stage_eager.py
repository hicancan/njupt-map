"""Stage optional HTTP representations of a compiled twin/1 eager section offline.

Usage: python -m src.twin.stage_eager build/twin build/eager-staging --brotli
The output must be new and separate from the build. Identity needs only Python;
--brotli uses Node's built-in zlib (quality 7; no npm or Python dependencies).
This does not install a server, change the compiler's output or enable another
client request. The canonical delivery remains manifest.json plus single ranges
of twin.pack.

The receipt binds the *exact input manifest bytes* to the *decoded* eager SHA.
A future release can pin both digests in its app shell. A client must verify
the decoded SHA, not just the length: edits can keep a section's size constant.
Never use the compressed file as a Range-addressable twin.pack. If explicitly
enabled, serve it as Content-Encoding: br on a distinct, immutable resource
with Vary: Accept-Encoding; leave all pack offsets relative to the raw pack.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def _span(section: object, start: int) -> int:
    if not isinstance(section, dict):
        raise ValueError("invalid section descriptor in manifest")
    offset, length = section.get("offset"), section.get("length")
    if type(offset) is not int or offset != start or type(length) is not int or length < 32:
        raise ValueError(f"invalid or non-contiguous section at offset {start}")
    return start + length


def _read_eager(source: Path) -> tuple[bytes, bytes]:
    manifest = (source / "manifest.json").read_bytes()
    desc = json.loads(manifest)
    if (not isinstance(desc, dict) or desc.get("format") != "njupt-twin/1"
            or desc.get("pack") != "twin.pack" or not isinstance(desc.get("chunks"), list)):
        raise ValueError("expected a compiled njupt-twin/1 manifest and twin.pack")
    end = _span(desc.get("eager"), 0)
    total = _span(desc.get("palette"), end)
    for chunk in desc["chunks"]:
        total = _span(chunk, total)
    with (source / "twin.pack").open("rb") as pack:
        if os.fstat(pack.fileno()).st_size != total:
            raise ValueError("section bounds do not cover this twin.pack")
        raw = pack.read(end)
    if len(raw) != end or raw[:4] != b"NJTS":
        raise ValueError("invalid or truncated NJTS eager section")
    meshes, instances, vertices, indices = struct.unpack_from("<4I", raw, 4)
    if 32 + 24 * meshes + 32 * instances + 16 * vertices + 4 * indices != end:
        raise ValueError("eager table sizes do not match the manifest range")
    return manifest, raw


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _brotli(data: bytes) -> bytes:
    js = """const fs = require('node:fs'), z = require('node:zlib');
const raw = fs.readFileSync(0);
const br = z.brotliCompressSync(raw, {params:{[z.constants.BROTLI_PARAM_QUALITY]:7}});
if (!z.brotliDecompressSync(br).equals(raw)) throw Error('Brotli round trip failed');
fs.writeFileSync(1, br);"""
    try:
        return subprocess.run(["node", "-e", js], input=data, stdout=subprocess.PIPE,
                              check=True).stdout
    except FileNotFoundError as error:
        raise ValueError("--brotli requires Node.js with built-in Brotli support") from error


def stage(source: Path, output: Path, *, brotli: bool = False) -> dict:
    source, output = source.resolve(strict=True), output.resolve()
    if output.is_relative_to(source) or source.is_relative_to(output):
        raise ValueError("choose a staging directory separate from the canonical build")
    if output.exists():
        raise FileExistsError(f"staging destination already exists: {output}")
    manifest, raw = _read_eager(source)
    manifest_sha, eager_sha = _sha(manifest), _sha(raw)
    name = f"eager-{manifest_sha}-{eager_sha}.bin"
    reps = {"identity": {"file": name, "bytes": len(raw), "sha256": eager_sha}}
    br = None
    if brotli:
        br = _brotli(raw)
        reps["br"] = {"file": name + ".br", "bytes": len(br), "sha256": _sha(br)}
    receipt = {"manifest_sha256": manifest_sha, "eager_sha256": eager_sha,
               "range": {"offset": 0, "length": len(raw)}, "representations": reps}

    output.parent.mkdir(parents=True, exist_ok=True)
    # Publish the entire set together; do not leave half-written siblings.
    with tempfile.TemporaryDirectory(prefix=".stage-eager-", dir=output.parent) as tmp:
        staged = Path(tmp) / "ready"
        staged.mkdir()
        (staged / name).write_bytes(raw)
        if br is not None:
            (staged / reps["br"]["file"]).write_bytes(br)
        (staged / "receipt.json").write_bytes((json.dumps(receipt, indent=2) + "\n").encode("utf-8"))
        staged.rename(output)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="existing compiler output directory")
    parser.add_argument("output", type=Path, help="new, separate staging directory")
    parser.add_argument("--brotli", action="store_true", help="also produce a verified quality-7 representation")
    args = parser.parse_args()
    try:
        receipt = stage(args.source, args.output, brotli=args.brotli)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"stage_eager: {error}\n")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

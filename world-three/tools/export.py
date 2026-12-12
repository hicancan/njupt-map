"""Compile a static Blender author module into a self-contained Meshopt + KTX2 GLB."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
MODULES = HERE.parent / "runtime" / "node_modules"
BASIS = MODULES / "basisu/bin/linux/x64/basisu"
PACK = MODULES / "gltfpack/cli.js"
KTX = "KHR_texture_basisu"
MESHOPT = "EXT_meshopt_compression"


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    if struct.unpack_from("<4sII", data) != (b"glTF", 2, len(data)):
        raise ValueError(f"{path.name}: not a complete GLB v2")
    n, tag = struct.unpack_from("<I4s", data, 12)
    size, kind = struct.unpack_from("<I4s", data, 20 + n)
    if tag != b"JSON" or kind != b"BIN\0" or size != len(data) - n - 28:
        raise ValueError(f"{path.name}: malformed GLB chunks")
    return json.loads(data[20:20 + n]), data[28 + n:]


def write_glb(path: Path, document: dict, payload: bytes) -> None:
    header = json.dumps(document, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    payload += b"\0" * (-len(payload) % 4)
    path.write_bytes(
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(header) + len(payload), len(header), b"JSON")
        + header + struct.pack("<I4s", len(payload), b"BIN\0") + payload
    )


def linear_images(doc: dict) -> set[int]:
    """Refuse a shared color/data texture rather than silently applying the wrong gamma."""
    channels = {True: set(), False: set()}
    for mat in doc.get("materials", []):
        for fields in (mat, mat.get("pbrMetallicRoughness", {})):
            for key, value in fields.items():
                if key.endswith("Texture") and isinstance(value, dict) and "index" in value:
                    idx = doc["textures"][value["index"]]["source"]
                    channels[key not in ("baseColorTexture", "emissiveTexture")].add(idx)
    if channels[True] & channels[False]:
        raise ValueError("Do not reuse color textures as data textures")
    return channels[True]


def add_lighting(path: Path, atlas: Path) -> None:
    """Bind the sole atlas to UV1 on tagged primitives, not to every material."""
    doc, blob = read_glb(path)
    if any("occlusionTexture" in mat for mat in doc["materials"]):
        raise ValueError("Do not overlay existing AO textures with baked AO")
    used = set()
    plain = set()
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            target = "TEXCOORD_1" in primitive["attributes"]
            (used if target else plain).add(primitive["material"])
    if not used or used & plain:
        raise ValueError("Expected isolated UV1 materials")
    blob += b"\0" * (-len(blob) % 4)
    data = atlas.read_bytes()
    view = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
    doc["bufferViews"].append(view)
    doc["buffers"][0]["byteLength"] = len(blob) + len(data)
    images = doc.setdefault("images", [])
    images.append({"name": "IndirectAO", "bufferView": len(doc["bufferViews"]) - 1,
                   "mimeType": "image/png"})
    textures = doc.setdefault("textures", [])
    textures.append({"source": len(images) - 1})
    for i in sorted(used):
        mat = doc["materials"][i]
        if mat.get("alphaMode", "OPAQUE") != "OPAQUE":
            raise ValueError("Baked receiving surfaces must be opaque and have no prior AO")
        mat["occlusionTexture"] = {"index": len(textures) - 1, "texCoord": 1}
    write_glb(path, doc, blob + data)


def tag_lighting(path: Path) -> None:
    """Record the extension-free GBA channel recipe; ordinary glTF still reads AO."""
    doc, blob = read_glb(path)
    tagged = [m for m in doc["materials"] if "occlusionTexture" in m]
    if not tagged or any(m["occlusionTexture"].get("texCoord") != 1 for m in tagged):
        raise ValueError("Bake atlas missing or no longer bound to UV1")
    for mat in tagged:
        mat.setdefault("extras", {})["campusBounce"] = "gba-sqrt-v1"
    write_glb(path, doc, blob)


def encode_textures(path: Path) -> None:
    # The npm build of gltfpack does not contain a Basis encoder. Convert images
    # first, before meshopt offsets exist; let gltfpack repack views afterwards.
    doc, binary = read_glb(path)
    if not doc.get("images"):
        return
    linear = linear_images(doc)
    replacements = {}
    for i, image in enumerate(doc["images"]):
        n = image["bufferView"]
        view = doc["bufferViews"][n]
        start = view.get("byteOffset", 0)
        mime = image["mimeType"]
        if mime != "image/png":
            raise ValueError(f"Only original generated PNG input is supported, found {mime}")
        src, dst = path.parent / f"{i}.png", path.parent / f"{i}.ktx2"
        src.write_bytes(binary[start:start + view["byteLength"]])
        subprocess.run([
            str(BASIS), "-file", str(src), "-output_file", str(dst),
            "-ktx2", "-uastc", "-uastc_level", "2", "-no_multithreading", "-mipmap",
            *(["-linear"] if i in linear else []),
        ], check=True, stdout=subprocess.DEVNULL)
        image["mimeType"] = "image/ktx2"
        replacements[n] = dst.read_bytes()

    for texture in doc["textures"]:
        texture.setdefault("extensions", {})[KTX] = {"source": texture.pop("source")}
    for field in ("extensionsUsed", "extensionsRequired"):
        doc.setdefault(field, []).append(KTX)
    payload = bytearray()
    for i, view in enumerate(doc["bufferViews"]):
        start = view.get("byteOffset", 0)
        block = replacements.get(i, binary[start:start + view["byteLength"]])
        payload.extend(b"\0" * (-len(payload) % 4))
        view.update(byteOffset=len(payload), byteLength=len(block))
        payload.extend(block)
    doc["buffers"][0]["byteLength"] = len(payload)
    write_glb(path, doc, bytes(payload))


def audit(path: Path) -> dict:
    doc, data = read_glb(path)
    if not doc.get("meshes") or MESHOPT not in doc["extensionsRequired"]:
        raise ValueError("Expected nonempty geometry with required meshopt compression")
    if any("uri" in b for b in doc["buffers"]):
        raise ValueError("External buffers are not allowed")
    for image in doc.get("images", []):
        if image.get("mimeType") != "image/ktx2" or KTX not in doc["extensionsRequired"]:
            raise ValueError("Missing KTX2 texture or extension")
        view = doc["bufferViews"][image["bufferView"]]
        offset = view.get("byteOffset", 0)
        if not data[offset:].startswith(b"\xabKTX 20\xbb\r\n\x1a\n"):
            raise ValueError("Bad KTX2 payload")
    return {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size,
        "meshes": len(doc["meshes"]), "ktx2": len(doc.get("images", [])),
        "triangles": sum(doc["accessors"][p["indices"]]["count"] // 3
                         for mesh in doc["meshes"] for p in mesh["primitives"]),
    }


def compile_model(author: Path, spec: Path, output: Path, blender: str = "blender",
                  bake_size: int = 0, bake_samples: int = 32, bake_light: Path | None = None) -> dict:
    if bake_light and not bake_size:
        raise ValueError("--bake-light needs a nonzero --bake-size")
    if bake_samples not in (32, 128):
        raise ValueError("Unsupported fixed sample count")
    if bake_size not in (0, 128, 256, 512, 1024):
        raise ValueError("Unsupported bake resolution")
    if output.suffix != ".glb":
        raise ValueError("Output name must end in .glb")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        raw, packed = Path(tmp) / "model.glb", Path(tmp) / "packed.glb"
        subprocess.run([
            blender, "--background", "--factory-startup", "--threads", "1",
            "--python-exit-code", "1", "--python", str(HERE / "blender_export.py"), "--",
            str(author.resolve()), str(spec.resolve()), str(raw.resolve()), str(bake_size), str(bake_samples),
            str(bake_light.resolve()) if bake_light else "",
        ], env={**os.environ, "PYTHONHASHSEED": "0", "OMP_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1", "TZ": "UTC"}, check=True)
        if bake_size:
            add_lighting(raw, Path(tmp) / "lighting.png")
        encode_textures(raw)
        subprocess.run(["node", str(PACK), "-i", str(raw), "-o", str(packed),
                        "-cc", "-vp", "16", "-vt", "16", "-vn", "12", "-km", "-mi"], check=True)
        if bake_size:
            tag_lighting(packed)
        report = audit(packed)
        packed.replace(output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author", required=True, type=Path)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--bake-size", type=int, default=0, help="Optional CPU AO + bounce atlas side")
    parser.add_argument("--bake-samples", type=int, choices=(32, 128), default=32)
    parser.add_argument("--bake-light", type=Path, help="Measured campus-daylight/v1 profile for the bake")
    args = parser.parse_args()
    with contextlib.ExitStack() as stack:
        if args.bake_size:
            lock = stack.enter_context(open("/tmp/p14-world-render.lock", "a"))
            fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(compile_model(**vars(args)), sort_keys=True))

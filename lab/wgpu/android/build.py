"""Build a signed offline NativeActivity package without Gradle, DEX or WebView."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from pack_contract import validate_pack
ABIS = {"arm64-v8a": "aarch64-linux-android", "x86_64": "x86_64-linux-android"}
MIN_API = 26
WIN = os.name == "nt"


def exe(path, batch=False):
    return Path(str(path) + ((".bat" if batch else ".exe") if WIN else ""))


def version(path):
    return tuple(map(int, re.findall(r"\d+", path.name)))


def run(*cmd, **kwargs):
    return subprocess.run(list(map(str, cmd)), check=True, **kwargs)


def out(*cmd):
    return run(*cmd, capture_output=True, text=True, encoding="utf-8").stdout


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def build_so(abi, target, llvm, tmp, target_dir, profile):
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(target_dir)
    env.setdefault("CARGO_BUILD_JOBS", "3")
    platform = "CARGO_TARGET_" + target.upper().replace("-", "_")
    env[platform + "_LINKER"] = str(exe(llvm / "clang"))
    # Rust invokes clang directly, avoiding Android's Windows cmd shim.
    env[platform + "_RUSTFLAGS"] = f"-C link-arg=--target={target}{MIN_API}"
    run("cargo", "build", "--profile", profile, "--locked", "--target", target, "--lib", cwd=ROOT, env=env)
    so = tmp / abi / "libtwinview_native.so"
    so.parent.mkdir()
    shutil.copy2(target_dir / target / profile / "libtwinview.so", so)
    run(exe(llvm / "llvm-strip"), "--strip-unneeded", so)
    load = [line for line in out(exe(llvm / "llvm-readelf"), "-lW", so).splitlines()
            if line.lstrip().startswith("LOAD ")]
    require(bool(load) and all(int(line.split()[-1], 16) >= 16384 for line in load),
            f"{abi}: ELF segments are not 16-KiB compatible")
    symbols = out(exe(llvm / "llvm-readelf"), "--dyn-syms", "--wide", so)
    require("ANativeActivity_onCreate" in symbols, f"{abi}: absent NativeActivity entry point")
    return so


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--sdk", type=Path, default=os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT"))
    p.add_argument("--ndk", type=Path, default=os.getenv("ANDROID_NDK_HOME"))
    p.add_argument("--target-dir", type=Path, default=os.getenv("CARGO_TARGET_DIR") or ROOT / "target")
    p.add_argument("--profile", choices=("release", "mobile"), default="release")
    p.add_argument("--abi", choices=ABIS, action="append", help="select ABI(s), default both")
    p.add_argument("--report", type=Path, help="write packaging verification JSON")
    v = p.parse_args()
    require(v.sdk is not None and v.sdk.is_dir(), "Set ANDROID_HOME to the Android SDK.")
    sdk = v.sdk.resolve()
    ndk = v.ndk or max((sdk / "ndk").iterdir(), key=version)
    outpath = v.out.resolve()
    outpath.parent.mkdir(parents=True, exist_ok=True)
    tool = max((sdk / "build-tools").iterdir(), key=version)
    platform = max((f for f in (sdk / "platforms").glob("android-*") if (f / "android.jar").is_file()), key=version)
    llvm = next((ndk / "toolchains" / "llvm" / "prebuilt").glob(("windows" if WIN else "linux") + "-*")) / "bin"
    require(os.environ.get("JAVA_HOME"), "Set JAVA_HOME for the SDK signing tools.")
    java = Path(os.environ["JAVA_HOME"]) / "bin"
    aapt = exe(tool / "aapt2")
    signer = exe(tool / "apksigner", True)
    align = exe(tool / "zipalign")
    target_dir = v.target_dir.resolve()
    abis = list(dict.fromkeys(v.abi or ABIS))
    with tempfile.TemporaryDirectory(prefix="twinview-native-") as td:
        t = Path(td)
        payload = t / "assets" / "data"
        payload.mkdir(parents=True)
        for f in ("manifest.json", "twin.pack"):
            shutil.copyfile(v.data / f, payload / f)
        manifest = json.loads((payload / "manifest.json").read_text(encoding="utf-8"))
        section_bytes = validate_pack(manifest, payload / "twin.pack")
        rooms = manifest["rooms"]
        ids = sorted(range(len(rooms)), key=lambda i: (hashlib.sha256(rooms[i].encode()).digest(), rooms[i]))
        (payload / "night.json").write_text(json.dumps(sorted(ids[:len(ids)//2])), encoding="utf-8")
        libs = {abi: build_so(abi, ABIS[abi], llvm, t, target_dir, v.profile) for abi in abis}
        raw = t / "base.apk"
        run(aapt, "link", "-o", raw, "--manifest", HERE / "AndroidManifest.xml", "-I", platform / "android.jar",
            "-A", payload.parent, "-0", "pack", "--version-code", "1", "--version-name", "0.2")
        with zipfile.ZipFile(raw, "a", compression=zipfile.ZIP_STORED) as z:
            for abi, so in libs.items():
                z.write(so, f"lib/{abi}/{so.name}")
        signed = t / "signed.apk"
        run(align, "-P", "16", "-f", "4", raw, t / "aligned.apk")
        run(exe(java / "keytool"), "-genkeypair", "-keystore", t / "debug.p12", "-storepass", "android",
            "-alias", "debug", "-dname", "CN=Twinview Native Debug", "-keyalg", "RSA", "-keysize",
            "2048", "-validity", "1000")
        run(signer, "sign", "--ks", t / "debug.p12", "--ks-pass", "pass:android", "--out", signed, t / "aligned.apk")
        run(signer, "verify", "--verbose", signed)
        run(align, "-c", "-P", "16", "4", signed)
        require("uses-permission:" not in out(aapt, "dump", "permissions", signed), "APK requests an unexpected permission")
        with zipfile.ZipFile(signed) as z:
            names = set(z.namelist())
            require(not any(n.endswith((".dex", ".js", ".wasm", ".html")) for n in names), "not a native-only package")
            require({n for n in names if n.endswith(".so")} ==
                    {f"lib/{abi}/libtwinview_native.so" for abi in abis}, "packaged ABI mismatch")
            for name in ("twin.pack", "manifest.json"):
                require(z.read(f"assets/data/{name}") == (v.data / name).read_bytes(), "packaged scene differs from input")
            require(z.getinfo("assets/data/twin.pack").compress_type == zipfile.ZIP_STORED, "asset pack must support direct ranges")
        shutil.copyfile(signed, outpath)
        result = {
            "path": str(outpath), "bytes": outpath.stat().st_size, "sha256": hashlib.sha256(outpath.read_bytes()).hexdigest(),
            "rust_profile": v.profile, "signing_identity": "ephemeral local test key",
            "abis": {abi: {"library_bytes": so.stat().st_size, "sha256": hashlib.sha256(so.read_bytes()).hexdigest()}
                     for abi, so in libs.items()},
            "pack_section_bytes": section_bytes,
            "pack_sha256": hashlib.sha256((v.data / "twin.pack").read_bytes()).hexdigest(),
            "elf_and_zip_alignment_bytes": 16384, "required_api": MIN_API, "has_code_dex": False, "internet_permission": False,
        }
        report = json.dumps(result, ensure_ascii=True, indent=2) + "\n"
        if v.report:
            v.report.write_text(report, encoding="utf-8")
        print(report, end="")


if __name__ == "__main__":
    main()

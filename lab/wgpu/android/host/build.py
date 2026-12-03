"""Build the SurfaceView shared library and generate its Kotlin bindings."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
ABIS = {"arm64-v8a": "aarch64-linux-android", "x86_64": "x86_64-linux-android"}
LIB = "libtwinview_native.so"
API = 26


def run(*args, capture=False, env=None):
    return subprocess.run(
        list(map(str, args)), cwd=ROOT, env=env, check=True,
        capture_output=capture, text=True, encoding="utf-8",
    ).stdout


def version(directory):
    return tuple(map(int, re.findall(r"\d+", directory.name)))


def verify(readelf, library):
    program = run(readelf, "-lW", library, capture=True)
    loads = [line for line in program.splitlines() if line.lstrip().startswith("LOAD ")]
    if not loads or not all(int(line.split()[-1], 16) >= 16384 for line in loads):
        raise SystemExit(f"{library}: ELF segments must be aligned to 16 KiB")
    found = run(readelf, "--dyn-syms", "--wide", library, capture=True)
    for symbol in ("TwinSurfaceHandle_acquire", "TwinSurfaceHandle_release",
                   "uniffi_twinview_native_fn_constructor_twinrenderer_open_asset"):
        if symbol not in found:
            raise SystemExit(f"{library}: missing entry point {symbol}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, default=os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT"))
    parser.add_argument("--ndk", type=Path, default=os.getenv("ANDROID_NDK_HOME"))
    parser.add_argument("--target-dir", type=Path, default=os.getenv("CARGO_TARGET_DIR") or ROOT / "target")
    parser.add_argument("--abi", action="append", choices=ABIS, help="defaults to both ABIs")
    parser.add_argument("--profile", default="mobile", choices=("mobile", "release"))
    args = parser.parse_args()
    ndk = args.ndk
    if ndk is None:
        if args.sdk is None:
            parser.error("set ANDROID_HOME or provide --ndk")
        ndk = max((args.sdk / "ndk").iterdir(), key=version)
    prebuilt = ndk / "toolchains" / "llvm" / "prebuilt"
    platform = "windows" if os.name == "nt" else "linux" if os.uname().sysname == "Linux" else "darwin"
    tools = next(prebuilt.glob(f"{platform}-*")) / "bin"
    suffix = ".exe" if os.name == "nt" else ""
    target_dir = args.target_dir.resolve()
    env = dict(os.environ, CARGO_TARGET_DIR=str(target_dir))
    env.setdefault("CARGO_BUILD_JOBS", "4")
    built = {}
    for abi in dict.fromkeys(args.abi or ABIS):
        target = ABIS[abi]
        prefix = f"CARGO_TARGET_{target.upper().replace('-', '_')}_"
        env[prefix + "LINKER"] = str(tools / f"clang{suffix}")
        env[prefix + "RUSTFLAGS"] = f"-C link-arg=--target={target}{API}"
        run("cargo", "build", "--locked", "--profile", args.profile, "--target", target, "--lib", env=env)
        library = target_dir / target / args.profile / LIB
        verify(tools / f"llvm-readelf{suffix}", library)
        built[abi] = library

    with tempfile.TemporaryDirectory(prefix="twinview-binding-") as td:
        kotlin = Path(td) / "kotlin"
        config = Path(td) / "android.toml"
        config.write_text(
            (ROOT / "uniffi.toml").read_text(encoding="utf8")
            .replace("[bindings.kotlin]", "[defaults.bindings.kotlin]"),
            encoding="utf8",
        )
        run("cargo", "run", "--locked", "--release", "--features", "bindgen", "--bin", "uniffi-bindgen",
            "--", "generate", next(iter(built.values())), "--language", "kotlin", "--config", config,
            "--out-dir", kotlin, "--no-format", env=env)
        bindings = list(kotlin.rglob("*.kt"))
        if len(bindings) != 1 or 'return "twinview_native"' not in bindings[0].read_text(encoding="utf8"):
            raise SystemExit("the generated binding does not load libtwinview_native.so")
        out = args.out.resolve()
        for abi, lib in built.items():
            dest = out / "jniLibs" / abi / LIB
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(lib, dest)
            run(tools / f"llvm-strip{suffix}", "--strip-unneeded", dest)
            verify(tools / f"llvm-readelf{suffix}", dest)
            print(f"{abi}: {dest.stat().st_size} B, ELF alignment verified")
        generated = out / "kotlin" / bindings[0].relative_to(kotlin)
        generated.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(bindings[0], generated)
        bridge = ROOT / "kotlin" / "twinview" / "TwinSurfaceHandle.kt"
        shutil.copy2(bridge, generated.with_name(bridge.name))
        print(generated)


if __name__ == "__main__":
    main()

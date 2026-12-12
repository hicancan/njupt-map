"""Create the pinned, localhost-only Web walk fixture; no teleport/places gate."""
import argparse
import html
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

STUDEV = "f638310f5c23fcd0a0ece7cbea1173ebccf9e6ae"
ENGINE = "3812bee536439dd4bcf8b9c43d82c2a580782573"
BRIDGE = "40e2472890989bd7ff5f987447814d2a4238cb07b660382b0d163e01573126a8"
FILES = {
    "launcher.js": "2ce56f09aee497c5db26086fb1a1cc8e30fa00fd41c49574672c6ab8fe624093",
    "lockworker.js": "91a5f8735bf944affec0b055d17645b208037cc14b68145c893e926ab5a136fb",
    "luanti.js": "f062a46986b1fdffad98d52f6d83f660c5566a3fab1271c341639858ccae1091",
    "volworker.js": "af6e5cb3fc536f9f03674bff649858d569af3eb0054357d963a02fa736e602be",
    "worker.js": "9cf6755f99a716a03bbe7a79564737b0ec96c545d4cfa5d308e35dfe8988b731",
    "luanti.wasm": "c6c1f7129677d347673697e939fb470cfaa59437d7fa47071776e3a8a38e7324",
    "packs/base.pack": "c71fbf8811ed963e0e9e2f700cb64da2e2d9e9dcf169c4fa88e3aaa7f1921cd8",
    "packs/certs.pack": "d975fc8f77dc4f2467fb75f354cfd75e1ee5ecf416d07f3f8e6b415f4ce97f6c",
}
# No place ID supplied: the launcher never looks up a saved/explicit arrival.
UNUSED_PLACES = "de209c5980cc6eb83cf151061d72172b2558b06298cce38fd9eadaac685e36b3"


def build(repo, assets, pack, output):
    world = output.resolve() / "world"
    world.mkdir(parents=True)
    blob = pack.read_bytes()
    digest = sha256(blob).hexdigest()
    pointer = dict(schema=1, engine=ENGINE, world=digest, places=UNUSED_PLACES, bridge=BRIDGE)
    (world / "release.json").write_text(json.dumps(pointer), encoding="utf-8")
    path = world / "assets" / digest / "world.pack"
    path.parent.mkdir(parents=True)
    path.write_bytes(blob)
    required = {f"{ENGINE}/{k}": v for k, v in FILES.items()}
    required[f"{BRIDGE}/bridge.pack"] = BRIDGE
    for rel, expected in required.items():
        raw = (assets / rel).read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f"wrong staged asset: {rel}")
        path = world / "assets" / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(raw)

    def source(name):
        return subprocess.check_output(
            ["git", "-C", str(repo), "show", STUDEV + ":" + name]
        )

    with tempfile.TemporaryDirectory() as work:
        for file in ("launch-mode.py", "stage.py", "arrivals.py"):
            (Path(work) / file).write_bytes(source("scripts/world/" + file))
        mode = subprocess.check_output(
            [sys.executable, str(Path(work) / "launch-mode.py"), str(world)], text=True
        ).strip()
    guest = json.loads(source("design/strings.json"))["world"]["guest"]
    for dep in ("runtime", "protocol", "launch-mode"):
        ts = source("src/campus/game/" + dep + ".ts")
        code = subprocess.check_output(
            ["node", "-e", "process.stdout.write(require('node:module').stripTypeScriptTypes("
             "require('node:fs').readFileSync(0,'utf8')))"], input=ts
        ).decode("utf-8")
        for module in ("protocol", "launch-mode"):
            code = code.replace(f"from './{module}'", f"from './{module}.js'")
        strings = json.dumps({"world": {"guest": guest}}, ensure_ascii=False, separators=(",", ":"))
        code = code.replace("import strings from '../../../design/strings.json';",
                            f"const strings={strings};")
        (world / (dep + ".js")).write_bytes(code.encode("utf-8"))
    (world / "runtime.html").write_text(
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<style>body{margin:0;overflow:hidden}</style></head><body data-world-launch-mode="'
        + html.escape(mode) + '"><script type="module" src="./runtime.js"></script></body></html>',
        encoding="utf-8",
    )
    print(mode)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("studev", "assets", "pack", "site"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    build(args.studev, args.assets, args.pack, args.site)

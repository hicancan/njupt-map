"""Build the two browser backends (cargo, wasm32 target, wasm-bindgen-cli 0.2.130)."""
import json
import os
from pathlib import Path
import subprocess

os.chdir(Path(__file__).resolve().parent)
subprocess.run(["cargo","build","--locked","--release","--target","wasm32-unknown-unknown","--lib"], check=True)
target=Path(json.loads(subprocess.check_output(["cargo","metadata","--no-deps","--format-version","1"]))["target_directory"])
subprocess.run(["wasm-bindgen","--target","web","--no-typescript","--out-dir","web/pkg",str(target/"wasm32-unknown-unknown/release/campus_render.wasm")],check=True)
# wgpu 0.20's WebGPU bindings predate the replacement of the component limit by
# a varying-slot limit. Normalize this single descriptor on our own import
# boundary; never monkey-patch GPUAdapter or drop other requested limits.
loader=Path("web/pkg/campus_render.js")
s=loader.read_text(encoding="utf-8")
call="const ret = arg0.requestDevice(arg1);"
assert s.count(call)==1, "bindings changed; review the WebGPU compatibility adapter"
loader.write_text(s.replace(call, """
            if (!('maxInterStageShaderComponents' in arg0.limits) &&
                'maxInterStageShaderComponents' in arg1.requiredLimits) {
                const limits = {...arg1.requiredLimits};
                delete limits.maxInterStageShaderComponents;
                // Surface vertex output occupies six varying slots.
                limits.maxInterStageShaderVariables = 6;
                arg1 = {...arg1, requiredLimits: limits};
            }
            const ret = arg0.requestDevice(arg1);"""),encoding="utf-8")

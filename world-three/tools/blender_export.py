"""In-process Blender side of the static author module contract. See export.py."""

import importlib.util
import json
from pathlib import Path
import random
import sys

import bpy


def main(author: Path, spec: Path, output: Path, bake_size: int, samples: int, light: Path | None) -> None:
    if bpy.app.version != (4, 3, 2):
        raise RuntimeError(f"Expected Blender 4.3.2, found {bpy.app.version_string}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    random.seed(0)
    sys.path.insert(0, str(author.parent))
    module_spec = importlib.util.spec_from_file_location(author.stem, author)
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[author.stem] = module
    module_spec.loader.exec_module(module)
    module.build(json.loads(spec.read_bytes()))
    if not any(obj.type == "MESH" for obj in bpy.context.scene.objects):
        raise RuntimeError(f"{author.name}: no mesh objects")
    # No external image files: author scripts generate and pack their own pixels.
    for image in bpy.data.images:
        if image.type == "IMAGE" and image.source != "GENERATED" and not image.packed_file:
            raise RuntimeError(f"Image {image.name} must be procedurally generated and packed")
    bpy.context.view_layer.update()
    if bake_size:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from bake import bake
        bake(output.parent, bake_size, samples, light)
    result = bpy.ops.export_scene.gltf(
        filepath=str(output), check_existing=False, export_format="GLB",
        export_yup=True, export_apply=True, export_normals=True,
        export_materials="EXPORT", export_texcoords=True, export_image_format="AUTO",
        export_extras=False, export_cameras=False, export_lights=False,
        export_animations=False, export_morph=False, export_skins=False,
        export_draco_mesh_compression_enable=False, use_renderable=True,
    )
    if "FINISHED" not in result:
        raise RuntimeError("glTF export failed")


if __name__ == "__main__":
    author, spec, output, size, samples, *light = sys.argv[sys.argv.index("--") + 1:]
    main(Path(author), Path(spec), Path(output), int(size), int(samples),
         Path(light[0]) if light and light[0] else None)

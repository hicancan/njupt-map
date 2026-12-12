"""Assemble a private reference-pose triptych from three equal pixel frames."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def assemble(reference, legacy, pilot, output, caption):
    src = [Image.open(name).convert("RGB") for name in (reference, legacy, pilot)]
    if len({im.size for im in src}) != 1:
        raise ValueError("photo and both rectified renders must share the same frame")
    width, height = src[0].size
    scale = min(1.0, 640 / width)
    stride = round(width * scale)
    pane_height = round(height * scale)
    board = Image.new("RGB", (3 * stride + 32, pane_height + 63), "#f2f2f0")
    d = ImageDraw.Draw(board)
    for i, (label, im) in enumerate(zip(("Campus reference", "World 1.0.26", "World Three"),
                                        src, strict=True)):
        x = 8 + i * (stride + 8)
        d.text((x, 11), label, "black")
        board.paste(im.resize((stride, pane_height), Image.Resampling.LANCZOS), (x, 29))
    d.text((8, pane_height + 43), caption, "black")
    output.parent.mkdir(parents=True, exist_ok=True)
    board.save(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "legacy", "pilot", "output"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--caption", required=True)
    a = p.parse_args()
    assemble(**vars(a))

"""Draw the original 128 px touch artwork, using a 4× antialiased vector raster."""
from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 128
SCALE = 4
WHITE = (255, 255, 255, 255)
DARK = (16, 22, 30, 149)

# Coordinate paths measured in 128 px icon space. Keep weight legible at 40 px.
ART = {
    "dig": [
        [(34,94),(75,53)],
        [(38,57),(55,44),(72,40),(90,49),(99,69),(88,60),(75,55),(62,50),(51,51),(38,57)],
    ],
    "place": [
        [(28,49),(53,35),(77,49),(53,64),(28,49),(28,78),(53,93),(77,78),(77,49)],
        [(53,64),(53,93)],
        [(83,32),(106,32)],
        [(95,21),(95,43)],
    ],
    "aux1": [
        [(56,51),(72,48),(84,60),(98,54)],
        [(72,48),(65,68),(80,73),(78,98)],
        [(65,68),(49,88),(31,88)],
        [(23,54),(42,54)],
        [(31,67),(48,67)],
    ],
}


def point(p):
    return tuple(round(SCALE * x) for x in p)


def draw(name):
    img = Image.new("RGBA", (SIZE*SCALE,) * 2)
    pen = ImageDraw.Draw(img)
    pen.rounded_rectangle((*point((5, 5)), *point((123, 123))), radius=21*SCALE, fill=DARK)
    for path in ART[name]:
        width = 7 if name != "aux1" or path not in ART[name][-2:] else 5
        r = width / 2
        pen.line([point(p) for p in path], fill=WHITE, width=width*SCALE, joint="curve")
        for x,y in (path[0], path[-1]):
            pen.ellipse((*point((x-r,y-r)), *point((x+r,y+r))), fill=WHITE)
    if name == "aux1":
        pen.ellipse((*point((74,25)), *point((88,39))), outline=WHITE, width=4*SCALE)
    return img.resize((SIZE,SIZE), Image.Resampling.BOX).quantize(
        colors=48, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)


def main():
    output = Path(__file__).resolve().parents[1] / "mods/campus/textures"
    output.mkdir(parents=True, exist_ok=True)
    for name in ART:
        draw(name).save(output / f"{name}_btn.png", optimize=True)


if __name__ == "__main__":
    main()

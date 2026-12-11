import numpy as np
from PIL import Image

from src.world.finished_grade import ink_texture, target_tops, voxel
from src.world.grade_seams import envelope


def test_eighth_metre_tops_do_not_jump_a_full_node():
    legacy = np.array([-17, -16])
    raw = np.array([-16.505, -16.495])
    tops = target_tops(legacy, raw, 1)
    assert tops.tolist() == [-128, -128]
    for q in range(-137, -119):
        y, h = voxel(q)
        assert 1 <= h <= 8
        assert 8 * y - 4 + h == q


def test_envelope_stops_at_other_material_and_reveals_conflicting_anchors():
    cells = {(i, 0): 4 for i in range(3)}
    cells[(0, 1)] = 3
    hi, _ = envelope(cells, [((0, 0), 3, (-1, 0))], 1, 3)
    lo, _ = envelope(cells, [((2, 0), 11, (3, 0))], -1, 3)
    assert (0, 1) not in hi
    assert hi[(0, 0)] == 3
    assert lo[(0, 0)] > hi[(0, 0)]


def test_paint_pattern_keeps_quarter_cell_coordinates():
    base = Image.new('RGB', (16, 16), (1, 2, 3))
    rgb = (220, 218, 211)
    paint = ink_texture(base, (1 << 0) | (1 << 15), rgb)
    assert paint.getpixel((1, 13)) == paint.getpixel((13, 1)) == rgb
    assert paint.getpixel((1, 1)) == paint.getpixel((13, 13)) == (1, 2, 3)

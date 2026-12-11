"""Generate original, deterministic campus textures from the column palette."""
import numpy as np
from PIL import Image


def write_textures(mod, palette):
    tex = mod / 'textures'; tex.mkdir(exist_ok=True)
    rng = np.random.default_rng(7)
    def tile(name, hexc, var=0.07, pattern=None):
        base = np.array([int(hexc[i:i + 2], 16) for i in (1, 3, 5)], float)
        n = rng.normal(0, var, (16, 16, 1))
        img = base * (1 + n)
        if pattern == 'brick':
            img[[3, 7, 11, 15], :, :] *= 0.86
            for r in range(4): img[r * 4:(r + 1) * 4, (r % 2) * 8, :] *= 0.86
        if pattern == 'glass':
            img[:, :, :] = base; img[0, :] = img[:, 0] = base * 0.7; img[2:5, 3, :] = img[3, 2:5, :] = 235
        Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(tex / f'campus_{name}.png')
    for n, col in (('paving', '#B9B6AE'), ('concrete', '#C9C6BF'), ('asphalt', '#3A3C3F'), ('path', '#A8A296'), ('steps', '#8F8D88'), ('slab', '#9C9890')):
        tile(n, col)
    tile('glass', '#7FA9C9', pattern='glass')
    for c, i in palette.items(): tile(f'wall_{i}', '#%02X%02X%02X' % c, 0.04, 'brick')

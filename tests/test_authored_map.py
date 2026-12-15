import json
import unittest

from PIL import Image
from shapely.geometry import shape

from src.map import build_authored
from src.map.authored import SOURCE


class AuthoredMapTest(unittest.TestCase):
    def test_authored_preview_covers_the_campus_and_surroundings(self):
        def read(file):
            return json.loads(file.read_text(encoding='utf8'))
        out = build_authored.OUT
        context = read(out / 'checks.json')['basemap_context']
        self.assertTrue(context['passed'])
        self.assertTrue(all(margin >= 300 for margin in context['margins_m']))
        for feature in read(SOURCE / 'campuses.geojson')['features']:
            xmin, ymin, xmax, ymax = shape(feature['geometry']).bounds
            left, bottom, right, top = context['preview']['bounds']
            self.assertTrue(left <= xmin < xmax <= right and bottom <= ymin < ymax <= top)
        with Image.open(out / 'basemap-preview.png') as preview:
            self.assertEqual(preview.format, 'PNG')
            self.assertGreater(len(preview.getcolors(preview.width * preview.height)), 3)


if __name__ == '__main__':
    unittest.main()

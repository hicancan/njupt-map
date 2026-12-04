"""Controls of the independent witness; separate from the production router."""
import unittest

from shapely.geometry import box, mapping

from audit_portal_trace import aperture_witness


def opening(width=1.2, depth=0.16, head=2.2):
    r = width / 2
    return {'mouth': [(0., -r), (0., r)], 'forward': (1., 0.),
            'head_z_m': head, 'foot_z_bounds_m': [-.05, .05],
            'polygon': mapping(box(-depth/2, -r, depth/2, r))}


def motion(y=0., z=0., reverse=False, lost_at_plane=False, incomplete=False):
    frame = lambda n: ((n/60, y, z), 0,
                       None if lost_at_plane and n in (-1,0,1) else {'kind':'outdoors'},
                       {'phase':'walking'})
    r = list(map(frame, range(-100, 2 if incomplete else 100)))
    return r[::-1] if reverse else r


class AuditChecks(unittest.TestCase):
    def test_declared_thin_wall_both_directions(self):
        for reverse in (False, True):
            w, = aperture_witness(opening(), motion(reverse=reverse))
            self.assertTrue(w['pass'])
            self.assertAlmostEqual(w['finite_jamb_gap_m'], .36)
            self.assertEqual(w['direction'], 'reverse' if reverse else 'forward')

    def test_undeclared_offset_narrow_head_grade_missing_footing_and_false_completion(self):
        controls = [
            (opening(), motion(y=.61)),  # crosses infinite plane, not this declared finite aperture
            (opening(), motion(y=.5)),   # centre inside, body penetrates jamb
            (opening(width=.44), motion()),
            (opening(head=1.5), motion()),
            (opening(), motion(z=.06)),
            (opening(), motion(lost_at_plane=True)),
            (opening(), motion(incomplete=True)),
        ]
        for o, trace in controls:
            w, = aperture_witness(o,trace)
            self.assertFalse(w['pass'],w)

    def test_wider_declared_jambs_cannot_hide_a_smaller_free_section(self):
        o = opening()
        o['polygon'] = mapping(box(-.1, -.2, .1, .2))
        w, = aperture_witness(o,motion())
        self.assertGreater(w['finite_jamb_gap_m'],0.)
        self.assertLess(w['aperture_cross_section_gap_m'],0.)
        self.assertFalse(w['pass'])


if __name__ == '__main__':
    unittest.main()

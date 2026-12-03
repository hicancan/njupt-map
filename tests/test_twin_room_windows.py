import unittest

from shapely.geometry import MultiPolygon, box

from twinview_compile.room_windows import WindowRooms


def wall(rooms, plate=None, cores=()):
    return WindowRooms([(n, 'C/B/1', p) for n, p in rooms],
                       {'C/B/1': plate if plate is not None else box(0, 0, 9, 10)}, {'C/B/1': cores})


def pick(w, x=-1.8, y=5, level=1):
    return w.room('C/B', level, x, y, -1, 0, 2.5)


class RoomWindowTests(unittest.TestCase):
    def test_misaligned_facade_still_links_first_adjacent_room(self):
        w = wall([('A', box(.2, 0, 4, 10))])
        self.assertEqual(pick(w), 'A')
        self.assertIsNone(pick(w, level=2))
        self.assertIsNone(pick(w, x=-2.79))

    def test_never_search_across_corridor_core_or_courtyard(self):
        self.assertIsNone(pick(wall([('behind hall', box(1.65, 0, 4, 10))])))
        self.assertIsNone(pick(wall([('behind core', box(.8, 0, 4, 10))],
                                    cores=[box(.1, 0, .69, 10)])))
        self.assertIsNone(pick(wall([('opposite wing', box(.8, 0, 4, 10))],
                                    plate=MultiPolygon([box(0, 0, .26, 10),box(.7, 0, 4, 10)]))))

    def test_wide_window_straddling_rooms_is_left_unassigned(self):
        w = wall([('A', box(.2, 0, 3, 5)),('B', box(.2, 5, 3, 10))])
        self.assertIsNone(pick(w, y=5.2))
        self.assertEqual(pick(w, y=6), 'B')

    def test_other_building_and_degenerate_touch_do_not_link(self):
        w = wall([('A', box(.2, 0, .30, 10)),('B', box(.4, 0, 4, 10))])
        self.assertIsNone(pick(w))
        self.assertIsNone(w.room('C/Elsewhere', 1, -1.8, 5, -1, 0, 2.5))

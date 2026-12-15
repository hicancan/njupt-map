"""Camera-frame, ground intersection and cross-validation regressions, no network/media."""
import unittest

import numpy as np

from src.bindings.panoramas.ground import assess, build, cast, direction, heading_from_links, Observation

flat = lambda x, y: 0.


def obs(name, origin, target):
    origin, target = np.array(origin, float), np.array(target, float)
    r = target-origin
    return Observation(name, origin, r/np.linalg.norm(r), target, 0, 0)


class PanoramaGround(unittest.TestCase):
    def test_spherical_past_nadir_and_no_sky_or_underfoot(self):
        np.testing.assert_allclose(direction(0, 97, 115), direction(0, -83, 65), atol=1e-12)
        np.testing.assert_allclose(cast([0,0,100],direction(0,0,45), flat), [0,98.4,1.6],atol=1e-6)
        np.testing.assert_allclose(cast([0,0,100],direction(0,0,45),lambda x,y:.2*y),
                                   [0,82.,18.],atol=1e-6)
        self.assertIsNone(cast([0,0,3],direction(0,0,-1),flat))
        self.assertIsNone(cast([0,0,-1],direction(0,0,45),flat))

    def test_independent_split_and_unobservable_yaw(self):
        a = obs("a",[0,0,100],[50,40,1.6])
        b = obs("b",[80,-60,90],[50,40,1.6])
        c = obs("c",[0,50,100],[65,75,1.6])
        self.assertEqual(assess([],flat)["status"],"unlocated")
        self.assertEqual(assess([a],flat)["status"],"single_ray")
        with self.assertRaises(ValueError):
            assess([a,a],flat)
        row = assess([a,b],flat)
        self.assertEqual(row["status"],"position_consistent")
        np.testing.assert_allclose(row["xy_m"],[50,40])
        self.assertIsNone(row["heading_deg"])
        self.assertEqual(len(row["source_holdouts"]),2)
        conflict = assess([a,b,c],flat)
        self.assertEqual(conflict["status"], "inconsistent_rays")
        self.assertIsNone(conflict["xy_m"])
        self.assertGreater(max(r["horizontal_m"] for r in conflict["source_holdouts"]),30)

    def test_directed_ground_arrow_only_constrains_its_source(self):
        a = np.array([0.,0.])
        self.assertIsNone(heading_from_links(a,[('a',[0,30],-12)]))
        ties = [('a',[0,30],-12),('b',[30,0],78),('c',[-30,0],-102)]
        self.assertEqual(heading_from_links(a,ties)["heading_deg"],12.)
        self.assertIsNone(heading_from_links(a,ties+[('d',[0,-30],-99)]))
        self.assertIsNone(heading_from_links(a,[('x',[0,20],0),('y',[0,40],0),('z',[0,30],0)]))

    def test_unavailable_aerial_keeps_observed_ray_and_no_pose(self):
        catalog=[{"scene":"a","view":"air","campus":"仙林","links":[{"name":"b","ath":"97","atv":"115"}]},
                 {"scene":"b","view":"gro","campus":"仙林","title":"place","links":[]}]
        out=build(catalog,{},flat)
        self.assertEqual(out["b"]["rays"][0]["status"],"aerial_pose_unresolved")
        self.assertIsNone(out["b"]["xy_m"])

    def test_case_insensitive_target_name_preserves_pose_id_and_no_single_ray_signoff(self):
        catalog = [
            {"scene": "a", "view": "air", "campus": "仙林", "links": [
                {"name": "xl_gro_WE_LOVE_NJUPT", "ath": "-23.73", "atv": "12.88"}]},
            {"scene": "xl_gro_we_love_njupt", "view": "gro", "campus": "仙林", "title": "sign", "links": []},
        ]
        cameras = {"a": {"status": "estimated", "heading_deg": 0, "xy_m": [0.,0.], "z_m": 100.}}
        result = build(catalog, cameras, flat)
        row = result["xl_gro_we_love_njupt"]
        self.assertEqual(row["status"], "single_ray")
        self.assertIsNone(row["xy_m"])
        self.assertIsNone(row["heading_deg"])
        self.assertEqual(row["rays"][0]["status"], "hypothesis")
        self.assertEqual(row["rays"][0]["ath_deg"], -23.73)

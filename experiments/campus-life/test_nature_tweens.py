"""Luanti uses first and last frames only; both nature layers must visibly pulse on film."""
import re, unittest
from pathlib import Path

class NativeOpacityTests(unittest.TestCase):
    def test_two_distinct_frames_per_layer(self):
        code=(Path(__file__).resolve().parents[2]/"world/mods/campus_life/nature.lua").read_text()
        fades=re.findall(r"alpha_tween=\{([^}]+)\}",code)
        self.assertEqual(len(fades),2)
        for fade in fades:
            a,b,style=fade.split(",")
            self.assertEqual(float(a),0)
            self.assertGreaterEqual(float(b),.75)
            self.assertEqual(style,'style="pulse"')
if __name__=="__main__": unittest.main()

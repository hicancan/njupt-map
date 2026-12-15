"""Normalize the documented public viewer scene items into observation bindings.

Input: JSON list `scenes` read from the running public Tour's scene API with
only name, north and content. Site scripts, actions and media are not retained.
A default view, compass marking or navigation icon is not a calibrated pose.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from src.map.authored import ROOT
SCENE = re.compile(r"loadscene\(\s*['\"]?(xl_[a-zA-Z0-9_]+)['\"]?\s*(?:,|\))")


def angle(value):
    if value is None:
        return None
    n = float(value)
    if not math.isfinite(n):
        raise ValueError("invalid angle")
    return n


def export(rows, names, tour_xml_sha256):
    result = {}
    for row in rows:
        name = row["name"]
        if name not in names:
            continue
        source = row["content"]
        if name in result or len(source) > 32768 or "<!" in source.replace("<!--", ""):
            raise ValueError(f"duplicate or invalid scene content: {name}")
        xml = ET.fromstring("<scene>" + source + "</scene>")
        view = xml.find("view")
        out = {"north_field_deg": angle(row.get("north")),
               "default_view": {**{k: angle(view.get(k)) for k in ("hlookat","vlookat","fov")},
                                "fovtype": view.get("fovtype")},
               "image_prealign_deg": {},
               "scene_navigation_icons": []}
        for image in xml.findall("image"):
            if image.get("prealign") is not None:
                a = [angle(v) for v in image.get("prealign").split("|")]
                if len(a) != 3:
                    raise ValueError(f"invalid prealign: {name}")
                out["image_prealign_deg"][image.get("if", "default")] = a
        for h in xml.findall("hotspot"):
            match = SCENE.search(h.get("onclick", ""))
            dst = h.get("linkedscene") or (match.group(1) if match else None)
            if dst not in names or h.get("ath") is None or h.get("atv") is None:
                continue
            out["scene_navigation_icons"].append({"target": dst, "ath": angle(h.get("ath")),
                                               "atv": angle(h.get("atv"))})
        result[name] = out
    if set(result) != names:
        raise ValueError("runtime scene list does not cover the pinned Xianlin catalog")
    return {"format": "njupt-panorama-runtime/1",
            "source": "https://campus.njupt.edu.cn/",
            "tour_xml_sha256": tour_xml_sha256,
            "scope": "public view defaults, raw compass values and UI icon links; no camera poses",
            "scenes": result}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path, help="locally captured public viewer scene items")
    p.add_argument("tour_xml", type=Path, help="original public tour.xml as served")
    p.add_argument("--output", type=Path, default=ROOT/"bindings/panoramas/runtime-reference.json")
    a = p.parse_args()
    catalog = json.loads((ROOT/"observations/panoramas/scenes.json").read_bytes())
    names = {s["scene"] for s in catalog["scenes"] if s["campus"] == "仙林"}
    data = export(json.loads(a.snapshot.read_bytes())["scenes"], names,
                  sha256(a.tour_xml.read_bytes()).hexdigest())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)+"\n",encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

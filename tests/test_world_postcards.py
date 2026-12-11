from pathlib import Path
import json

from PIL import Image

from src.world.review.postcards import assemble, digest
from src.world.review.postcard_capture import run


def test_postcard_deck_binds_previews_to_package_and_review(tmp_path):
    root = Path(__file__).resolve().parents[1]
    roster = json.loads((root / "world/postcards.json").read_bytes())
    pack = tmp_path / "world.pack"
    pack.write_bytes(b"representative package")
    sha = digest(pack)
    inputs = tmp_path / "intake"
    out = tmp_path / "out"

    pending = assemble(roster, pack, inputs, out)
    assert (pending["paired"], pending["reviewed"], pending["pass"]) == (0, 0, 0)
    assert not pending["review_target_met"] and len(pending["cards"]) == 20

    receipt = {
        "eligibility": "aligned", "pack_sha256": sha, "builder": "builder-1",
        "camera_receipt_sha256": "a" * 64, "binding_sha256": "b" * 64,
    }
    for card in roster["cards"]:
        room = inputs / card["scene"]
        room.mkdir(parents=True)
        game, pano = room / "game.png", room / "panorama.png"
        Image.new("RGB", (240, 200), "green").save(game)
        Image.new("RGB", (240, 200), "blue").save(pano)
        data = dict(receipt, scene=card["scene"], reference_sha256=digest(pano), game_sha256=digest(game))
        (room / "capture.json").write_text(json.dumps(data), encoding="utf-8")

    images = assemble(roster, pack, inputs, out)
    assert (images["paired"], images["reviewed"], images["pass"]) == (20, 0, 0)
    assert not images["review_target_met"]
    for number, card in enumerate(images["cards"]):
        review = {
            "pair_sha256": card["pair_sha256"], "blind": True, "reviewer": "reviewer-2",
            "identified_place": "landmark", "identity_correct": True,
            "material_mismatches": [] if number < 16 else ["material location mismatch"],
        }
        (inputs / card["scene"] / "review.json").write_text(json.dumps(review), encoding="utf-8")

    passed = assemble(roster, pack, inputs, out)
    assert passed["pass"] == 16 and passed["review_target_met"]
    first = inputs / roster["cards"][0]["scene"]
    (first / "review.json").unlink()
    regressed = assemble(roster, pack, inputs, out, passed)
    assert regressed["regressed"] == [roster["cards"][0]["scene"]]
    assert not regressed["review_target_met"]

    # A new package cannot inherit the previous deck's evidence.
    pack.write_bytes(b"another package")
    assert assemble(roster, pack, inputs, out)["paired"] == 0


def test_serial_plan_uses_registered_faces_and_keeps_unlocated_slots(tmp_path):
    root = Path(__file__).resolve().parents[1]
    roster = json.loads((root / "world/postcards.json").read_bytes())
    first, second = (r["scene"] for r in roster["cards"][:2])
    pack = tmp_path / "world.pack"
    pack.write_bytes(b"candidate")
    source = tmp_path / "faces"
    face_dir = source / first
    face_dir.mkdir(parents=True)
    faces = {}
    for name in "frblud":
        p = face_dir / f"{name}.png"
        Image.new("RGB", (64, 64), "grey").save(p)
        faces[name] = digest(p)
    (tmp_path / "visual").mkdir()
    control = tmp_path / "visual" / f"{first}.json"
    control.write_text(json.dumps({
        "scene": first, "face_sha256": {"f": faces["f"]}, "controls": [{"face": "f"}],
    }), encoding="utf-8")
    bindings = tmp_path / "bindings.json"
    bindings.write_text(json.dumps({"scenes": {
        first: {"status": "verified_pose", "xy_m": [17, -24], "z_m": -12, "heading_deg": 91,
                "cube_level_status": "verified_level", "input_sha256": digest(control)},
        second: {"status": "estimated"},
    }}), encoding="utf-8")
    views = tmp_path / "views.json"
    views.write_text(json.dumps({"views": {first: {
        "faces_sha256": faces, "view_status": "framed", "source_format": "png",
        "ath": 0, "atv": 0, "frustum": {"width": 480, "height": 270, "vfov": 55},
    }}}), encoding="utf-8")

    report = run(roster, pack, source, views, bindings, tmp_path / "out", dry_run=True)
    assert len(report) == 20
    assert [s for s, card in report.items() if card["state"] == "ready"] == [first]
    assert report[first]["camera"]["eye_xyz"] == [16.5, -11.5, -24.5]
    assert report[second]["state"] == "unavailable"
    Image.new("RGB", (64, 64), "white").save(face_dir / "f.png")
    report = run(roster, pack, source, views, bindings, tmp_path / "out", dry_run=True)
    assert "registered hash" in report[first]["reason"]

from pathlib import Path
import json

from PIL import Image

from src.world.review.postcards import assemble, digest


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
    assert not pending["postcard_gate"] and len(pending["cards"]) == 20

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
    assert not images["postcard_gate"]
    for number, card in enumerate(images["cards"]):
        review = {
            "pair_sha256": card["pair_sha256"], "blind": True, "reviewer": "reviewer-2",
            "identified_place": "landmark", "identity_correct": True,
            "material_mismatches": [] if number < 16 else ["material location mismatch"],
        }
        (inputs / card["scene"] / "review.json").write_text(json.dumps(review), encoding="utf-8")

    passed = assemble(roster, pack, inputs, out)
    assert passed["pass"] == 16 and passed["postcard_gate"]
    first = inputs / roster["cards"][0]["scene"]
    (first / "review.json").unlink()
    regressed = assemble(roster, pack, inputs, out, passed)
    assert regressed["regressed"] == [roster["cards"][0]["scene"]]
    assert not regressed["postcard_gate"]

    # A new package cannot inherit the previous deck's evidence.
    pack.write_bytes(b"another package")
    assert assemble(roster, pack, inputs, out)["paired"] == 0
